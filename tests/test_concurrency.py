import os
import stat
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp-server"))

import server


def _dir_fsync_calls(open_calls, fsync_calls, directory):
    dir_fd = None
    for call in open_calls:
        if call.args and str(call.args[0]) == str(directory):
            dir_fd = call.return_value
    return [call for call in fsync_calls if dir_fd is not None and call.args == (dir_fd,)]


def test_atomic_write_directory_fsync(tmp_path, monkeypatch):
    target = tmp_path / "note.md"
    real_open = os.open
    real_fsync = os.fsync
    open_calls = []
    fsync_calls = []

    def tracked_open(path, flags, mode=0o777):
        fd = real_open(path, flags, mode)
        call = type("C", (), {"args": (path, flags, mode), "return_value": fd})()
        open_calls.append(call)
        return fd

    def tracked_fsync(fd):
        fsync_calls.append(type("C", (), {"args": (fd,)})())
        return real_fsync(fd)

    monkeypatch.setattr(os, "open", tracked_open)
    monkeypatch.setattr(os, "fsync", tracked_fsync)

    server._atomic_write(target, "hello")

    assert target.read_text(encoding="utf-8") == "hello"
    dir_flags = [c.args[1] for c in open_calls if str(c.args[0]) == str(tmp_path)]
    assert dir_flags, "directory fsync should open target directory"
    assert any(flag & os.O_RDONLY == os.O_RDONLY for flag in dir_flags)
    assert _dir_fsync_calls(open_calls, fsync_calls, tmp_path), "directory fsync should fsync directory fd"


def test_atomic_create(tmp_path, monkeypatch):
    target = tmp_path / "created.md"
    real_open = os.open
    open_calls = []

    def tracked_open(path, flags, mode=0o777):
        fd = real_open(path, flags, mode)
        open_calls.append(type("C", (), {"args": (path, flags, mode), "return_value": fd})())
        return fd

    monkeypatch.setattr(os, "open", tracked_open)

    server._atomic_create(target, "first")

    assert target.read_text(encoding="utf-8") == "first"
    create_calls = [c for c in open_calls if str(c.args[0]) == str(target)]
    assert create_calls, "atomic create should open target path"
    flags, mode = create_calls[0].args[1], create_calls[0].args[2]
    assert flags & os.O_CREAT
    assert flags & os.O_EXCL
    assert flags & os.O_WRONLY
    if os.name != "nt":
        assert stat.S_IMODE(mode) == 0o644

    with pytest.raises(FileExistsError):
        server._atomic_create(target, "second")

    assert target.read_text(encoding="utf-8") == "first"


def test_atomic_cleanup(tmp_path, monkeypatch):
    target = tmp_path / "cleanup.md"
    real_mkstemp = tempfile.mkstemp
    created = {}

    def tracked_mkstemp(*args, **kwargs):
        fd, name = real_mkstemp(*args, **kwargs)
        created["tmp"] = name
        return fd, name

    monkeypatch.setattr(tempfile, "mkstemp", tracked_mkstemp)

    def boom(*args, **kwargs):
        raise RuntimeError("replace failed")

    monkeypatch.setattr(os, "replace", boom)

    with pytest.raises(RuntimeError, match="replace failed"):
        server._atomic_write(target, "data")

    assert not target.exists()
    leftovers = list(tmp_path.iterdir())
    assert leftovers == []
    assert "tmp" in created
    assert not Path(created["tmp"]).exists()
