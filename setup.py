"""Build the Go shared library as part of the Python distribution."""

import shutil
import subprocess
from pathlib import Path

from setuptools import Extension, setup
from setuptools.command.bdist_wheel import bdist_wheel
from setuptools.command.build_ext import build_ext


class GoBuild(build_ext):
    def get_ext_filename(self, ext_name):
        return str(Path(*ext_name.split(".")).with_suffix(".so"))

    def build_extension(self, ext):
        destination = Path(self.get_ext_fullpath(ext.name)).resolve()
        build_dir = Path(self.build_temp).resolve()
        build_dir.mkdir(parents=True, exist_ok=True)
        library = build_dir / "_golibcue.so"
        subprocess.run(
            ["go", "build", "-buildmode=c-shared", "-o", str(library), "."],
            cwd=Path(__file__).resolve().parent / "golibcue",
            check=True,
        )
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(library, destination)


class GoWheel(bdist_wheel):
    def get_tag(self):
        # The shared library is loaded by ctypes and has no Python ABI dependency.
        _, _, platform = super().get_tag()
        return "py3", "none", platform


setup(
    ext_modules=[Extension("cue._golibcue", sources=[])],
    cmdclass={"build_ext": GoBuild, "bdist_wheel": GoWheel},
)
