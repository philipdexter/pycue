"""Evaluate configuration and validate Python data using CUE."""

import cue

SERVICE_SCHEMA = """
close({
    name: string
    port: int & >=1024 & <=65535
    replicas: *1 | (int & >=1)
})
"""


def main():
    schema = cue.compile(SERVICE_SCHEMA)
    candidates = [
        {"name": "api", "port": 8080},
        {"name": "worker", "port": 9000, "replicas": 3},
        {"name": "invalid", "port": 80},
    ]

    for candidate in candidates:
        data = cue.dumps(candidate)
        if schema.unifies_with(cue.compile(data)):
            # Unify with the schema to apply its defaults and materialize the result.
            print(cue.loads(f"({SERVICE_SCHEMA.strip()}) & ({data})"))
        else:
            print(f"Invalid configuration: {candidate}")

    value = cue.compile('{host: "localhost", ports: [8080, 9000]}')
    for key, child in value:
        print(f"{key}: {child.to_python()}")


if __name__ == "__main__":
    main()
