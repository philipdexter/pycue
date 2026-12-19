"""Python bindings for the CUE data constraint language."""

import base64
import json
import math
import re
import unicodedata
import weakref

from cue.golibcue import CueError, call

__all__ = ["CueError", "CueValue", "compile", "dumps", "loads"]


class CueValue:
    """An evaluated CUE value, which may contain unresolved constraints."""

    def __init__(self, source):
        if not isinstance(source, str):
            raise ValueError("CueValue requires CUE source text")
        self._own(call("compile", source=source))

    def _own(self, handle):
        self._handle = handle
        self._finalizer = weakref.finalize(self, call, "release", id=handle)

    @classmethod
    def _from_handle(cls, handle):
        value = cls.__new__(cls)
        value._own(handle)
        return value

    def _call(self, op, **arguments):
        return call(op, id=self._handle, **arguments)

    def unifies_with(self, other):
        if not isinstance(other, CueValue):
            raise TypeError("unification requires a CueValue")
        return self._call("unifies", other=other._handle)

    def is_bottom(self):
        return self._call("kind") == "bottom"

    def is_null(self):
        return self._call("kind") == "null"

    def is_bool(self):
        return self._call("kind") == "bool"

    def is_int(self):
        return self._call("kind") == "int"

    def is_float(self):
        return self._call("kind") == "float"

    def is_string(self):
        return self._call("kind") == "string"

    def is_bytes(self):
        return self._call("kind") == "bytes"

    def is_struct(self):
        return self._call("kind") == "struct"

    def is_list(self):
        return self._call("kind") == "list"

    def __str__(self):
        return self._call("format")

    def __iter__(self):
        if self.is_struct():
            return (
                (name, self._from_handle(self._call("field", field=name)))
                for name in self._call("fields")
            )
        if self.is_list():
            return (
                self._from_handle(self._call("element", index=index))
                for index in range(self._call("length"))
            )
        raise ValueError("can only iterate over a struct or list")

    def _convert(self, kind):
        if self._call("kind") != kind:
            raise ValueError(f"cannot convert CUE value to {kind}")
        return self._call(kind)

    def to_bool(self):
        return self._convert("bool")

    def __bool__(self):
        return self.to_bool()

    def to_int(self):
        return int(self._convert("int"))

    def __int__(self):
        return self.to_int()

    def to_float(self):
        return float(self._convert("float"))

    def __float__(self):
        return self.to_float()

    def to_string(self):
        return self._convert("string")

    def to_bytes(self):
        return base64.b64decode(self._convert("bytes"))

    def _validate_concrete(self):
        try:
            self._call("validate")
        except CueError as exc:
            raise ValueError(str(exc)) from exc

    def to_dict(self):
        if not self.is_struct():
            raise ValueError("can only convert CUE structs to dicts")
        self._validate_concrete()
        return {key: value.to_python() for key, value in self}

    def to_list(self):
        if not self.is_list():
            raise ValueError("can only convert CUE lists to lists")
        self._validate_concrete()
        return [value.to_python() for value in self]

    def to_python(self):
        kind = self._call("kind")
        if kind == "null":
            return None
        if kind == "struct":
            return self.to_dict()
        if kind == "list":
            return self.to_list()
        if kind in ("bool", "int", "float", "string", "bytes"):
            return getattr(self, f"to_{kind}")()
        raise ValueError(f"cannot convert {self!s} to Python")


def compile(source):
    """Compile CUE source into a CueValue."""
    return CueValue(source)


def loads(source):
    """Compile CUE source and convert concrete data to Python."""
    return compile(source).to_python()


_IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_]*\Z")
_KEYWORDS = {
    "else",
    "fallback",
    "false",
    "for",
    "func",
    "if",
    "import",
    "in",
    "let",
    "null",
    "otherwise",
    "package",
    "true",
    "try",
}


def _quote_string(value):
    # CUE text is UTF-8; reject unpaired Unicode surrogates before serializing.
    value.encode("utf-8")
    return json.dumps(value, ensure_ascii=False)


def _label(key):
    if not isinstance(key, str):
        raise TypeError("CUE struct keys must be strings")
    if not unicodedata.is_normalized("NFC", key):
        raise ValueError("CUE struct keys must be NFC-normalized")
    if _IDENTIFIER.fullmatch(key) and key not in _KEYWORDS:
        return key
    return _quote_string(key)


def dumps(value):
    """Serialize Python data to compact CUE source."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("CUE does not support non-finite floats")
        return repr(value)
    if isinstance(value, str):
        return _quote_string(value)
    if isinstance(value, bytes):
        return "'" + "".join(f"\\x{byte:02x}" for byte in value) + "'"
    if isinstance(value, dict):
        return "{" + ",".join(f"{_label(key)}:{dumps(item)}" for key, item in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ",".join(map(dumps, value)) + "]"
    raise TypeError(f"unsupported CUE value: {type(value).__name__}")
