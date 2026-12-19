# HTTP service configured with CUE

The Python service reads [`config.cue`](config.cue), selects a configuration environment, and uses the resulting data to configure its listening address, log level and JSON routes. The CUE file contains the schema, defaults, shared settings, environment-specific values and derived URL.

From the repository root, install the development dependencies with `uv sync` and inspect the effective configuration.

```sh
uv run python examples/http_service/app.py --environment development
uv run python examples/http_service/app.py --environment production
```

Start the development server and request two configured routes.

```sh
uv run python examples/http_service/app.py --environment development --serve
```

In another terminal:

```sh
curl http://127.0.0.1:8080/health
curl http://127.0.0.1:8080/debug
```

The production profile listens on port 8081 and returns HTTP 403 from `/debug`. Both environments bind to localhost by default. Stop the server with Ctrl+C.

Try changing the production port to `70000` or setting its logging level to `"DEBUG"`. CUE rejects those configurations before the server starts. Use `--config path/to/other.cue` to load a different configuration file.
