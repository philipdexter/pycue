"""Run a small HTTP service configured by CUE, using Python's standard library."""

import argparse
import json
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import cue

DEFAULT_CONFIG = Path(__file__).with_name("config.cue")


def load_config(path, environment):
    """Evaluate the CUE file and select an environment's concrete configuration."""
    config = cue.loads(path.read_text(encoding="utf-8"))
    environments = config["environments"]
    if environment not in environments:
        available = ", ".join(sorted(environments))
        raise ValueError(f"Unknown environment {environment!r}. Available: {available}")
    return environments[environment]


def serve(config):
    """Serve the configured routes as JSON responses."""
    logging.basicConfig(level=config["logging"]["level"])

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            route = config["routes"].get(urlsplit(self.path).path)
            if route is None:
                route = {"status": 404, "message": "Not found"}
            body = json.dumps(
                {
                    "service": config["name"],
                    "environment": config["environment"],
                    "message": route["message"],
                }
            ).encode("utf-8")
            self.send_response(route["status"])
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            logging.info(format, *args)

    server_config = config["server"]
    with ThreadingHTTPServer((server_config["host"], server_config["port"]), Handler) as server:
        logging.info("Serving %s at %s", config["name"], server_config["url"])
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            logging.info("Shutting down")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--environment", default="development")
    parser.add_argument("--serve", action="store_true", help="Start the HTTP server")
    args = parser.parse_args()

    try:
        config = load_config(args.config, args.environment)
    except (OSError, cue.CueError, ValueError, KeyError) as exc:
        parser.error(str(exc))

    if args.serve:
        serve(config)
    else:
        print(json.dumps(config, indent=2))


if __name__ == "__main__":
    main()
