"""Differential checks against the same CUE version as the embedded evaluator."""

import json
import os
import subprocess

import pytest

import cue


@pytest.fixture(scope="module")
def cli():
    path = os.environ.get("CUE_CLI")
    if not path:
        pytest.skip("set CUE_CLI to the CUE v0.18.0 executable")
    version = subprocess.run([path, "version"], capture_output=True, text=True, check=True)
    assert version.stdout.splitlines()[0] == "cue version v0.18.0"
    return path


@pytest.mark.parametrize(
    "source",
    [
        '{a: 1 + 2, b: [true, null, "hé😀"]}',
        "#Spec: {a: int}\nx: #Spec & {a: 2}",
        "{a: *3 | int, b?: string}",
        "{a: [for n in [1, 2, 3] {n * 2}]}",
        'import "strings"\nname: strings.ToUpper("cue")',
        "@experiment(functions)\nlet double = func(x: int) -> int: x * 2\nresult: double(21)",
        "#A: {a: int}\nx: {#A..., a: 2, b: 1}",
    ],
)
def test_cli_export(cli, source):
    result = subprocess.run(
        [cli, "export", "-"], input=source, capture_output=True, text=True, check=True
    )
    assert cue.loads(source) == json.loads(result.stdout)


@pytest.mark.parametrize("source", ["{a: 1, a: 2}", "{a!: int}", "{a: int}"])
def test_cli_rejects_nonconcrete_data(cli, source):
    result = subprocess.run([cli, "export", "-"], input=source, capture_output=True, text=True)
    assert result.returncode != 0
    with pytest.raises((cue.CueError, ValueError)):
        cue.loads(source)
