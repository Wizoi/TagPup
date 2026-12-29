"""A program of a test's own at a path of its choosing (`standin`): an .exe Windows finds by name on PATH, as it finds
uv, gh or ffmpeg, which runs a few lines of Python on the base interpreter."""
import importlib.util
import io
import os
import sys
import zipfile


def standin(path, script):
    """A program at `path` that runs `script` on the base Python: distlib's launcher, a shebang, the script zipped."""
    pip = importlib.util.find_spec("pip")
    assert pip is not None, "pip's distlib launcher makes the stand-ins: the test environment is made with pip"
    with open(os.path.join(os.path.dirname(pip.origin), "_vendor", "distlib", "t64.exe"), "rb") as handle:
        launcher = handle.read()
    body = io.BytesIO()
    with zipfile.ZipFile(body, "w") as archive:
        archive.writestr("__main__.py", script)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(launcher + b'#!"' + sys._base_executable.encode() + b'"\n' + body.getvalue())
