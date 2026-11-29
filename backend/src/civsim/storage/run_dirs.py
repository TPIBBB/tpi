"""run 的紀錄資料夾放在哪裡。

本機模式（civsim run）：    runs/<config 名稱>/seed<seed>/
API 模式（civsim serve）：  runs/<config 名稱>/<run_id>/

API 模式的同一個 run 有三個程式在寫紀錄：世界在 world-api（civsim serve），政府在 civsim govern，
digiRunner 的存取紀錄另外匯出（civsim export-access-log）。後兩者用 run_id 找到 serve 建的資料夾，
所以同一個 run 的紀錄都在一起。
"""

from __future__ import annotations

from pathlib import Path


def api_run_dir(root: str | Path, config_name: str, run_id: str) -> Path:
    return Path(root) / config_name / run_id


def run_id_taken(run_id: str, root: str | Path = "runs") -> bool:
    """root/<任何 config 名稱>/ 底下已經有這個 run_id。"""
    root = Path(root)
    return root.is_dir() and any((d / run_id).exists() for d in root.iterdir())


def find_run_dir(run_id: str, root: str | Path = "runs") -> Path | None:
    """在 root/<任何 config 名稱>/ 底下找 run_id 的資料夾；找不到回傳 None。"""
    root = Path(root)
    if not run_id or not root.is_dir():
        return None
    found = sorted(d / run_id for d in root.iterdir() if (d / run_id).is_dir())
    if len(found) > 1:
        raise ValueError(f"找到好幾個 run {run_id} 的資料夾（{'、'.join(map(str, found))}），用 --out 指定")
    return found[0] if found else None
