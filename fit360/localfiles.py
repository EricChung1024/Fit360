"""從資料夾讀入資料檔（本機執行、測試用；正式環境從 Supabase 快照讀）。技術說明。"""
from __future__ import annotations

from pathlib import Path

from .data import guess_kind


def read_dir(path: str | Path) -> dict[str, bytes]:
    files = {}
    for p in sorted(Path(path).iterdir()):
        if p.suffix.lower() not in (".csv", ".xlsx"):
            continue
        k = guess_kind(p.name)
        if k:
            files[k] = p.read_bytes()
    return files
