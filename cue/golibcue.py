"""Private, memory-owned interface to the embedded CUE evaluator."""

import ctypes
import json
from pathlib import Path


class CueError(Exception):
    """An error reported by the CUE evaluator."""


try:
    _library = ctypes.CDLL(str(Path(__file__).with_name("_golibcue.so")))
except OSError as exc:
    raise ImportError("Cannot load the CUE library. Run `make golibcue` or install PyCUE.") from exc

_library.CueCall.argtypes = [ctypes.c_char_p]
_library.CueCall.restype = ctypes.c_void_p
_library.CueFree.argtypes = [ctypes.c_void_p]
_library.CueFree.restype = None


def call(op, **arguments):
    request = json.dumps({"op": op, **arguments}, ensure_ascii=False).encode("utf-8")
    pointer = _library.CueCall(request)
    try:
        response = json.loads(ctypes.string_at(pointer))
    finally:
        _library.CueFree(pointer)
    if "error" in response:
        raise CueError(response["error"])
    return response["value"]
