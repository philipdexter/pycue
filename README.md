# PyCUE Go

[![CI](https://github.com/philipdexter/pycue/actions/workflows/ci.yml/badge.svg)](https://github.com/philipdexter/pycue/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/pycue-go)](https://pypi.org/project/pycue-go/)

Use the [CUE data constraint language](https://cuelang.org/) directly from Python. PyCUE Go embeds CUE v0.18.0, so you can evaluate configuration, validate data against constraints, and check whether values unify from the same Python process.

## Installation

The distribution is named `pycue-go` and the Python module is `cue`.

Install from [PyPI](https://pypi.org/project/pycue-go/).

```sh
uv add pycue-go
```

Or with pip:

```sh
pip install pycue-go
```

Prebuilt wheels are available for Linux (x86-64 and ARM64) and macOS 12+ (Intel and Apple Silicon), and contain the compiled CUE evaluator. Building from source requires Go 1.26+ and a C compiler.

## Quickstart

Evaluate CUE expressions and load the results as ordinary Python data.

```python
import cue

config = cue.loads("""
    #Service: {
        name: string
        port: int & >=1024 & <=65535
        replicas: *1 | (int & >=1)
    }

    api: #Service & {name: "api", port: 8080}
    worker: #Service & {name: "worker", port: 9000, replicas: 3}
""")

assert config == {
    "api": {"name": "api", "port": 8080, "replicas": 1},
    "worker": {"name": "worker", "port": 9000, "replicas": 3},
}
```

### Call CUE functions

Use built-in functions and import packages from the CUE standard library. The embedded CUE v0.18 evaluator also supports experimental user-defined functions through `@experiment(functions)`.

```python
import cue

result = cue.loads("""
    @experiment(functions)

    import (
        "strings"
        "list"
    )

    let double = func(x: int) -> int: x * 2
    answer: double(21)
    greeting: strings.ToUpper("hello")
    total: list.Sum([1, 2, 3])
""")

assert result == {"answer": 42, "greeting": "HELLO", "total": 6}
```

Declare helper functions with `let` or as CUE definitions (`#Name`) so `cue.loads` exports only the concrete data. See the [CUE functions experiment](https://cue.dev/docs/reference/experiments/functions/) for the syntax.

### Validate Python data against CUE constraints

Compile a schema once and check compatibility with Python data. CUE unification checks consistency, even when some values are still incomplete.

```python
schema = cue.compile("""
    close({
        name: string
        port: int & >=1024 & <=65535
    })
""")

assert schema.unifies_with(cue.compile(cue.dumps({"name": "api", "port": 8080})))
assert not schema.unifies_with(cue.compile(cue.dumps({"name": "api", "port": 80})))
```

### Serialize and inspect values

```python
payload = {"message": "hello", "flags": [True, None], "data": b"\x00\xff"}
assert cue.loads(cue.dumps(payload)) == payload

for name, value in cue.compile('{host: "localhost", port: 8080}'):
    print(name, value.to_python())
```

`cue.loads` resolves default values and requires concrete data. Use `cue.compile` when working with unresolved constraints.

## API reference

| Function | Description |
| --- | --- |
| `cue.compile(source)` | Compile CUE source into a `CueValue`. Constraints can remain unresolved. |
| `cue.loads(source)` | Compile and convert concrete CUE data to Python. |
| `cue.dumps(value)` | Serialize supported Python data as compact CUE syntax. |
| `value.unifies_with(other)` | Check whether two compiled values are consistent when unified. |
| `value.to_python()` | Convert a concrete `CueValue` to its Python equivalent. |
| `str(value)` | Format the value as CUE source. |

`CueValue` provides `is_null`, `is_bool`, `is_int`, `is_float`, `is_string`, `is_bytes`, `is_struct`, `is_list`, and `is_bottom` predicates. `is_bottom()` also identifies non-concrete scalar constraints, following CUE's concrete-kind API. Use `to_bool`, `to_int`, `to_float`, `to_string`, `to_bytes`, `to_dict`, or `to_list` for explicit conversions. Iterate over a struct to obtain `(name, CueValue)` pairs, or over a list to obtain individual values.

Supported Python data includes `None`, booleans, integers, finite floats, Unicode strings, bytes, lists, and dictionaries with NFC-normalized string keys. Native evaluator failures raise `cue.CueError`. Incomplete data and incorrect conversion requests raise `ValueError`, while unsupported serialization types raise `TypeError`.

## Development

Install Python 3.10+, [uv](https://docs.astral.sh/uv/), [Go 1.26+](https://go.dev/dl/), and a C compiler. On macOS, install the Xcode command line tools.

```sh
git clone https://github.com/philipdexter/pycue.git
cd pycue
uv sync
uv run python example.py
make lint
make test
make go-test
```

The Python suite uses pytest, Hypothesis and a 100% branch-coverage requirement. The Go suite exercises the native evaluator with the race detector. To also compare results with the CUE CLI, install the pinned version and run the complete suite.

```sh
go install cuelang.org/go/cmd/cue@v0.18.0
CUE_CLI="$(go env GOPATH)/bin/cue" make test
```

Hypothesis generates inputs for property-based tests. The round-trip property checks that `loads(dumps(value))` preserves generated Python data, including nested lists and dictionaries. A second property checks CUE function results against Python integer arithmetic. Run both with statistics:

```sh
uv run python -m pytest -k 'round_trip or function_arithmetic' --hypothesis-show-statistics
```

Run `make golibcue` after changing the native Go code. `uv build` builds a source distribution and a platform-specific wheel containing the shared library.

## Releasing to PyPI

The [release workflow](https://github.com/philipdexter/pycue/actions/workflows/publish.yml) builds the source archive and tested Linux (manylinux x86-64 and ARM64) and macOS (Intel and Apple Silicon) wheels. Run it manually from GitHub Actions to check the release artifacts. Manual runs build and test distributions without uploading them.

For the first upload, configure a [pending Trusted Publisher](https://pypi.org/manage/account/publishing/) on PyPI using these settings.

| Setting | Value |
| --- | --- |
| PyPI project name | `pycue-go` |
| GitHub owner | `philipdexter` |
| Repository | `pycue` |
| Workflow name | `publish.yml` |
| Environment | `pypi` |

To publish, first make sure CI passes on `master`. Push a version tag matching `project.version` in `pyproject.toml`. The release workflow checks that the tag matches the package version and points to a commit on `master`, then publishes the tested distributions.

```sh
git tag -a v0.2.0 -m "Release v0.2.0"
git push origin v0.2.0
```

PyPI creates the project on the first successful upload. For subsequent releases, update the version in `pyproject.toml`, run `uv lock`, and commit and push those changes before creating the next version tag.

## License

[Apache 2.0](LICENSE). The embedded Go dependencies retain their [third-party license notices](THIRD_PARTY_LICENSES).
