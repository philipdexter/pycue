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

## Example: configure a Python application with CUE

CUE can serve as your application's configuration format in place of TOML or YAML. The [HTTP service example](examples/http_service/) uses a single CUE file for schema validation, defaults, shared settings, and environment-specific overrides. Python reads the evaluated configuration as a dictionary.

### `config.cue`

```cue
// The schema defines a complete, validated service configuration.
#Route: {
	status:  *200 | 400 | 403 | 404 | 503
	message: string
}

#Config: {
	name:        string & !=""
	environment: "development" | "production"

	server: {
		host: *"127.0.0.1" | (string & !="")
		port: *8080 | (int & >=1024 & <=65535)
		url:  "http://\(host):\(port)"
	}

	logging: {
		level: *"INFO" | "DEBUG" | "WARNING" | "ERROR"
	}

	routes: {
		[=~"^/[A-Za-z0-9/_-]*$"]: #Route
	}

	// Production may not use debug logging.
	if environment == "production" {
		logging: level: "INFO" | "WARNING" | "ERROR"
	}
}

// Common settings are unified with each environment's overrides.
#Common: #Config & {
	name: "catalog"
	routes: {
		"/":       {message: "Welcome to the catalog"}
		"/health": {message: "ok"}
	}
}

environments: {
	development: #Common & {
		environment: "development"
		logging: level:   "DEBUG"
		routes: "/debug": {message: "Development mode"}
	}

	production: #Common & {
		environment: "production"
		server: port: 8081
		routes: "/debug": {
			status:  403
			message: "Debugging is disabled in production"
		}
	}
}
```

This configuration declares the permitted server ports, logging levels and routes. The `#Common` definition shares settings between the two environments, and the URL is computed from the selected host and port. The production environment additionally forbids debug logging.

### Load configuration in Python

The complete program is in [`examples/http_service/app.py`](examples/http_service/app.py). Its configuration loading code follows the same pattern as reading a YAML or TOML file.

```python
from pathlib import Path

import cue

source = Path("examples/http_service/config.cue").read_text(encoding="utf-8")
config = cue.loads(source)["environments"]["production"]

assert config["server"]["port"] == 8081
assert config["server"]["url"] == "http://127.0.0.1:8081"
assert config["logging"]["level"] == "INFO"
assert config["routes"]["/debug"]["status"] == 403
```

Run the program from the checkout after `uv sync` to print the resolved configuration.

```sh
uv run python examples/http_service/app.py --environment development
uv run python examples/http_service/app.py --environment production
```

Start the development HTTP service and request a configured route.

```sh
uv run python examples/http_service/app.py --environment development --serve
```

In a second terminal:

```sh
curl http://127.0.0.1:8080/health
```

```json
{"service": "catalog", "environment": "development", "message": "ok"}
```

If you change the production port to `70000` or its logging level to `"DEBUG"`, `cue.loads` raises `CueError` before the server starts. Passing `--config` lets the program read another CUE file with the same configuration structure.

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
