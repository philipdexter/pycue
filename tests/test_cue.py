import gc
import importlib.util
import math
import unicodedata
from concurrent.futures import ThreadPoolExecutor

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

import cue
from cue import golibcue


@pytest.mark.parametrize(
    ("source", "kind", "expected"),
    [
        ("null", "null", None),
        ("false && true", "bool", False),
        ("true", "bool", True),
        ("1 + 2", "int", 3),
        ("1.0", "float", 1.0),
        ("1 + 3.9", "float", 4.9),
        ('"hé😀"', "string", "hé😀"),
        (r'"a\u0000b"', "string", "a\x00b"),
        (r"'\x03abc\x00\xff'", "bytes", b"\x03abc\x00\xff"),
        ("''", "bytes", b""),
        ("{a: 1, b: [{c: 2}]}", "struct", {"a": 1, "b": [{"c": 2}]}),
        ("", "struct", {}),
        ("[1, 2, {a: 3}]", "list", [1, 2, {"a": 3}]),
        ("[]", "list", []),
    ],
)
def test_conversions(source, kind, expected):
    value = cue.compile(source)
    for name in ("bottom", "null", "bool", "int", "float", "string", "bytes", "struct", "list"):
        assert getattr(value, f"is_{name}")() == (name == kind)
    result = value.to_python()
    assert result == expected
    assert type(result) is type(expected)
    assert cue.loads(source) == expected


@pytest.mark.parametrize("number", [-(2**63), 2**63 - 1, 2**63, 10**100, -(10**100)])
def test_integer_precision(number):
    value = cue.compile(str(number))
    assert value.to_int() == number
    assert int(value) == number


def test_float_outside_python_range():
    with pytest.raises(cue.CueError):
        cue.compile("1e1000").to_float()


def test_scalar_protocols():
    assert bool(cue.compile("false")) is False
    assert bool(cue.compile("true")) is True
    assert float(cue.compile("2.0")) == 2.0
    assert str(cue.compile('"ok" + "k"')) == '"okk"'
    assert str(cue.compile("1")) == "1"


@pytest.mark.parametrize(
    "method", ["to_bool", "to_int", "to_float", "to_string", "to_bytes", "to_dict", "to_list"]
)
def test_wrong_type(method):
    with pytest.raises(ValueError):
        getattr(cue.compile("null"), method)()


@pytest.mark.parametrize("source", ["missing", "{a:", "{a: 1, a: 2}", "_|_"])
def test_compile_errors(source):
    with pytest.raises(cue.CueError):
        cue.compile(source)


def test_invalid_source():
    with pytest.raises(ValueError):
        cue.compile(1)


@pytest.mark.parametrize("source", ["int", "<3", "1 | 2", "{a: int}", "{a!: int}", "[int]"])
def test_incomplete_values(source):
    with pytest.raises(ValueError):
        cue.loads(source)
    assert cue.compile(source).unifies_with(cue.compile(source))


def test_incomplete_kind():
    value = cue.compile("int")
    assert value.is_bottom()
    assert not value.is_int()


def test_defaults_and_constraints():
    assert cue.loads("*1 | int") == 1
    assert cue.loads("{a: *1 | int, b?: string, #Hidden: int, _private: 2}") == {"a": 1}
    assert cue.loads("[1, ...int]") == [1]
    assert cue.compile("*1 | int").unifies_with(cue.compile("2"))
    assert list(cue.compile("{a!: int}")) == []


def test_definitions_and_strict_embedding():
    assert cue.loads("#A: {a: int}\nx: #A & {a: 2}") == {"x": {"a": 2}}
    with pytest.raises(cue.CueError):
        cue.compile("#A: {a: int}\nx: {#A, a: 2, b: 1}")
    assert cue.loads("#A: {a: int}\nx: {#A..., a: 2, b: 1}") == {"x": {"a": 2, "b": 1}}


def test_cue_functions():
    source = """
        @experiment(functions)

        import (
            "strings"
            "list"
        )

        let double = func(x: int) -> int: x * 2
        answer: double(21)
        greeting: strings.ToUpper("hello")
        total: list.Sum([1, 2, 3])
        count: len([1, 2, 3])
    """
    assert cue.loads(source) == {"answer": 42, "greeting": "HELLO", "total": 6, "count": 3}


def test_function_requires_experiment():
    with pytest.raises(cue.CueError, match="requires @experiment"):
        cue.compile("let double = func(x: int) -> int: x * 2\nresult: double(21)")


def test_function_argument_constraint():
    with pytest.raises(cue.CueError):
        cue.compile(
            "@experiment(functions)\n"
            "let double = func(x: int) -> int: x * 2\n"
            'result: double("wrong")'
        )


@given(st.integers(), st.integers())
@settings(max_examples=100, deadline=None)
def test_function_arithmetic(left, right):
    source = f"""
        @experiment(functions)
        #Add: func(a: int, b: int) -> int: a + b
        result: #Add({cue.dumps(left)}, {cue.dumps(right)})
    """
    assert cue.loads(source) == {"result": left + right}


def test_unifies():
    value = cue.compile("{a: 1}")
    assert value.unifies_with(cue.compile("{a: <3}"))
    assert not value.unifies_with(cue.compile("{a: 2}"))
    assert value.unifies_with(cue.compile("{b: int}"))
    assert not cue.compile("close({a: int})").unifies_with(cue.compile("{b: 2}"))
    with pytest.raises(TypeError):
        value.unifies_with("{a: 1}")


def test_iterators():
    value = cue.compile('[1, 2, {"a.b": 3}]')
    first = iter(value)
    second = iter(value)
    assert int(next(first)) == 1
    assert int(next(first)) == 2
    assert int(next(second)) == 1
    assert next(first).to_dict() == {"a.b": 3}
    with pytest.raises(StopIteration):
        next(first)
    assert [child.to_python() for child in value] == [1, 2, {"a.b": 3}]
    assert [(key, int(child)) for key, child in cue.compile("{a: 1, b: 2}")] == [("a", 1), ("b", 2)]
    with pytest.raises(ValueError):
        iter(cue.compile("1"))


def test_ownership():
    value = cue.compile("[1, 2]")
    parent_handle = value._handle
    iterator = iter(value)
    child = next(iterator)
    child_handle = child._handle
    del value, iterator
    gc.collect()
    with pytest.raises(cue.CueError, match="invalid CUE value handle"):
        golibcue.call("kind", id=parent_handle)
    assert int(child) == 1
    del child
    gc.collect()
    with pytest.raises(cue.CueError, match="invalid CUE value handle"):
        golibcue.call("kind", id=child_handle)


def test_concurrent_calls():
    with ThreadPoolExecutor(max_workers=8) as pool:
        values = list(pool.map(lambda number: cue.loads(f"{{n: {number}}}"), range(100)))
    assert values == [{"n": number} for number in range(100)]


def test_library_load_failure(monkeypatch):
    def fail(_):
        raise OSError("missing library")

    monkeypatch.setattr(golibcue.ctypes, "CDLL", fail)
    spec = importlib.util.spec_from_file_location("broken_library", golibcue.__file__)
    module = importlib.util.module_from_spec(spec)
    with pytest.raises(ImportError, match="Cannot load the CUE library"):
        spec.loader.exec_module(module)


@pytest.mark.parametrize("value", [math.inf, -math.inf, math.nan])
def test_nonfinite_dumps(value):
    with pytest.raises(ValueError):
        cue.dumps(value)


@pytest.mark.parametrize("value", [object(), {1: "number key"}, (1, 2)])
def test_unsupported_dumps(value):
    with pytest.raises(TypeError):
        cue.dumps(value)


@pytest.mark.parametrize("value", ["\ud800", {"\ud800": 1}])
def test_invalid_unicode(value):
    with pytest.raises(ValueError):
        cue.dumps(value)


def test_non_normalized_key():
    with pytest.raises(ValueError, match="NFC"):
        cue.dumps({"e\u0301": 1})


def test_compact_dumps():
    assert cue.dumps([{"a": 1}, {"b": 2}, {"c": [2, "hi"]}]) == '[{a:1},{b:2},{c:[2,"hi"]}]'
    assert cue.dumps(1.0) == "1.0"
    assert cue.dumps(True) == "true"
    value = {"_private": 1, "#definition": 2, "null": 3, "a.b": 4, "": 5, "a\x00b": 6}
    assert cue.loads(cue.dumps(value)) == value


scalar = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(),
    st.floats(allow_nan=False, allow_infinity=False),
    st.text(),
    st.binary(),
)
python_values = st.recursive(
    scalar,
    lambda children: (
        st.lists(children, max_size=5)
        | st.dictionaries(
            st.text().map(lambda text: unicodedata.normalize("NFC", text)), children, max_size=5
        )
    ),
    max_leaves=15,
)


@given(python_values)
@settings(max_examples=150, deadline=None)
def test_round_trip(value):
    result = cue.loads(cue.dumps(value))
    assert result == value
    assert type(result) is type(value)
