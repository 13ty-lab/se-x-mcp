"""Build index pipeline: collect vault rows + snapshot metadata, optional ArcticDB write."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path


def _setup_sys_path() -> None:
    mcp_server_dir = Path(__file__).resolve().parents[1] / "mcp-server"
    mcp_server_str = str(mcp_server_dir)
    if mcp_server_str not in sys.path:
        sys.path.insert(0, mcp_server_str)


_setup_sys_path()

from frontmatter import _mtime_iso, _read_meta_prefix
from text_utils import _tag_list


def collect_rows(root: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for path in sorted(root.rglob("*.md")):
        if any(part.startswith("_") for part in path.parts):
            continue
        meta = _read_meta_prefix(path)
        if not meta:
            continue
        rel = path.relative_to(root).as_posix()
        tags_raw = meta.get("tags")
        tags_list = _tag_list(tags_raw)
        tags = ", ".join(sorted(set(tags_list)))
        rows.append(
            {
                "relpath": rel,
                "topic": path.parent.name,
                "title": str(meta.get("title", "")),
                "source": str(meta.get("source_url") or meta.get("normalized_url") or meta.get("source", "")),
                "tags": tags,
            }
        )
    return rows


def collect_snapshot(root: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for path in sorted(root.rglob("*.md")):
        if any(part.startswith("_") for part in path.parts):
            continue
        rel = path.relative_to(root).as_posix()
        sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
        mtime = _mtime_iso(path)
        rows.append(
            {
                "relpath": rel,
                "sha256": sha256,
                "mtime": mtime,
            }
        )
    return rows


def write_to_arctic(rows: list[dict[str, str]], db_uri: str) -> None:
    import arcticdb as adb
    import pandas as pd

    df = pd.DataFrame(rows)
    ac = adb.Arctic(db_uri)
    lib = ac.get_library("research", create_if_missing=True)
    lib.write("vault_rows", df)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--vault", type=Path, default=Path("vault"))
    parser.add_argument("--json", action="store_true", dest="json_output")
    parser.add_argument("--db-uri", type=str, required=True)
    args = parser.parse_args(argv)

    vault: Path = args.vault
    rows = collect_rows(vault)

    if args.json_output:
        print(json.dumps(rows, indent=2))
        return

    try:
        write_to_arctic(rows, args.db_uri)
        print(f"indexed {len(rows)} rows")
    except ImportError:
        print("ARCTICDB_UNAVAILABLE: install arcticdb and pandas")


if __name__ == "__main__":
    main()
