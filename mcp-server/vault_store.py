"""Vault filesystem operations, atomic writes and generated per-topic index."""

import os
import tempfile
from pathlib import Path
from typing import Final
from urllib.parse import quote

import config
from frontmatter import _read_frontmatter, _read_meta_prefix
from text_utils import _md_cell, _md_link_title


def _ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path, 0o777)
    except OSError:
        pass


def _vault() -> Path:
    vault_dir = config.VAULT_DIR
    _ensure_dir(vault_dir)
    return vault_dir


def _find_existing_by_hash(hash8: str) -> Path | None:
    vault = _vault()
    matches = sorted(vault.glob(f"*/*-{hash8}.md"))
    return matches[0] if matches else None


def _fsync_directory(path: Path) -> None:
    flags = os.O_RDONLY
    if hasattr(os, "O_DIRECTORY"):
        flags |= os.O_DIRECTORY
    dir_fd = None
    try:
        dir_fd = os.open(str(path), flags)
        os.fsync(dir_fd)
    except (PermissionError, OSError, AttributeError):
        pass
    finally:
        if dir_fd is not None:
            os.close(dir_fd)


def _atomic_write(path: Path, content: str) -> None:
    _ensure_dir(path.parent)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", suffix=".md", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, str(path))
        try:
            os.chmod(path, 0o644)
        except OSError:
            pass
        _fsync_directory(path.parent)
    except Exception:
        try:
            os.unlink(tmp_name)
        except Exception:
            pass
        raise


def _atomic_create(path: Path, content: str) -> None:
    _ensure_dir(path.parent)
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    fd = os.open(str(path), flags, 0o644)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.chmod(path, 0o644)
        except OSError:
            pass
        _fsync_directory(path.parent)
    except Exception:
        try:
            os.unlink(path)
        except Exception:
            pass
        raise


_VAULT_TEMP_SUFFIXES: Final = (
    ".tmp",
    ".temp",
    ".swp",
    ".bak",
    ".orig",
    ".rej",
    "~",
    ".tmp.md",
    ".temp.md",
    ".md.tmp",
    ".md.temp",
    ".md.swp",
    ".md.bak",
    ".md.orig",
    ".md.rej",
    ".md~",
)


def is_vault_document(path: Path, include_synthesis: bool = True) -> bool:
    """Return True only for a direct vault/<topic>/*.md document.

    With include_synthesis=False, kind is read from the document resolved against
    CWD or VAULT_DIR. One-part names also scan direct topic directories under
    VAULT_DIR; a name is rejected only when every resolved match is synthesis.
    """
    if "\x00" in str(path):
        return False

    parts = path.parts
    if len(parts) == 1:
        name = parts[0]
    elif len(parts) == 3 and parts[0] == "vault":
        topic = parts[1]
        if topic in {".", ".."} or topic.startswith(".") or "\\" in topic:
            return False
        name = parts[2]
    else:
        return False
    if "\\" in name:
        return False

    if not name.endswith(".md") or name == ".md":
        return False
    if name.startswith("_") or name.startswith("."):
        return False
    if name in {"_index.md", "INDEX.md", "README.md"}:
        return False
    if name.endswith(_VAULT_TEMP_SUFFIXES):
        return False

    if not include_synthesis:
        vault_dir = config.VAULT_DIR
        if len(parts) == 1:
            candidates: tuple[Path, ...] = (Path.cwd() / path, vault_dir / path)
            meta_paths = [item for item in candidates if item.is_file()]
            try:
                meta_paths.extend(
                    topic_dir / name
                    for topic_dir in vault_dir.iterdir()
                    if topic_dir.is_dir()
                    and not topic_dir.is_symlink()
                    and not topic_dir.name.startswith(".")
                    and (topic_dir / name).is_file()
                )
            except OSError:
                pass
        else:
            topic, name = parts[1], parts[2]
            candidates = (
                Path.cwd() / path,
                vault_dir / path,
                vault_dir / "vault" / topic / name,
                vault_dir / topic / name,
            )
            meta_paths = [item for item in candidates if item.is_file()]
        if not meta_paths:
            return False
        kinds = {
            str(_read_meta_prefix(item).get("kind") or "").strip()
            for item in meta_paths
        }
        if kinds == {"synthesis"}:
            return False

    return True


def _render_index(topic_dir: Path) -> None:
    rows: list[str] = []
    for p in sorted(topic_dir.glob("*.md"), key=lambda item: item.name.lower()):
        if p.name == "_index.md":
            continue
        result = _read_frontmatter(p)
        if result is None:
            continue
        meta, raw = result
        title = str(meta.get("title") or p.name)
        saved = str(meta.get("fetched_at") or meta.get("created_at") or "")
        source = str(
            meta.get("source_url")
            or meta.get("normalized_url")
            or meta.get("source")
            or ""
        )
        link = f"[{_md_link_title(title)}]({quote(p.name)})"
        raw_universal_newlines = raw.replace("\r\n", "\n").replace("\r", "\n")
        rows.append(
            f"| {_md_cell(saved)} | {link} | {len(raw_universal_newlines)} | {_md_cell(source)} |"
        )
    lines = [
        "| data | tytuł | znaki | URL |",
        "|---|---|---:|---|",
        *rows,
    ]
    _atomic_write(topic_dir / "_index.md", "\n".join(lines) + "\n")


def _topic_md_files(base: Path) -> list[Path]:
    if not base.is_dir():
        return []
    out: list[Path] = []
    for path in sorted(base.glob("*.md")):
        if not is_vault_document(Path("vault") / base.name / path.name):
            continue
        out.append(path)
    return out
