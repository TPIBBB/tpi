"""civsim govern 那一端的紀錄。

API 模式的世界在 world-api（civsim serve）跑，紀錄寫在 runs/<config 名稱>/<run_id>/。政府在 civsim govern
這個程式裡，它呼叫 LLM 的紀錄只有這裡知道，所以 govern 把下面兩個檔案寫進同一個資料夾：

- llm_calls.jsonl  政府每次呼叫 LLM（決策、反思）一行，格式和本機模式相同，civsim llm-stats 可以直接讀。
                   每跑完一天就寫一次，跑到一半出錯時，已經花掉的呼叫也查得到。
- government.json  這次政府的設定與結果：controller、有沒有經過 digiRunner（client_id、換 token 次數）、
                   LLM 的模型與 prompt 版本、跑完了還是中途停止。
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from civsim.gateway.client import HttpWorldClient, run_government


class GovernLog:
    def __init__(self, out_dir: Path):
        self.out_dir = Path(out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.llm_calls = 0  # 已經寫出幾筆

    def sync_llm_calls(self, controller) -> None:
        """把政府新的 LLM 呼叫紀錄（LLMGovernment.calls）接在 llm_calls.jsonl 後面。沒有 calls 的政府就跳過。"""
        calls = getattr(controller, "calls", None) or []
        new = calls[self.llm_calls:]
        if not new:
            return
        with (self.out_dir / "llm_calls.jsonl").open("a", encoding="utf-8") as f:
            for call in new:
                f.write(json.dumps(asdict(call), ensure_ascii=False, default=str) + "\n")
        self.llm_calls = len(calls)

    def write_info(self, info: dict) -> None:
        (self.out_dir / "government.json").write_text(
            json.dumps(info, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def llm_meta() -> dict:
    """和本機模式 meta.json 的 llm 欄位相同：供應商、模型、temperature、seed、prompt 版本、還沒鎖定的設定。"""
    from civsim.agents.government import GOV_PROMPT_VERSION
    from civsim.agents.llm_client import llm_settings, unlocked_settings

    settings = llm_settings()
    return {**settings, "prompt_version": GOV_PROMPT_VERSION, "unlocked": unlocked_settings(settings)}


def run_and_record(client: HttpWorldClient, controller, controller_name: str, out_dir: Path | None,
                   on_day: Callable[[dict], None] | None = None,
                   on_reflect: Callable[[dict, dict], None] | None = None) -> dict:
    """run_government，再加上把政府端的紀錄寫進 out_dir。out_dir 是 None 就不寫。

    run 一開始就已經跑完時不寫，免得蓋掉上次的 government.json。
    """
    if out_dir is None or client.run_status()["status"] == "finished":
        return run_government(client, controller, on_day=on_day, on_reflect=on_reflect)

    log = GovernLog(out_dir)
    counts = {"days": 0, "reflections": 0}

    def day(result: dict) -> None:
        counts["days"] += 1
        log.sync_llm_calls(controller)
        if on_day:
            on_day(result)

    def reflect(report: dict, result: dict) -> None:
        counts["reflections"] += 1
        log.sync_llm_calls(controller)
        if on_reflect:
            on_reflect(report, result)

    status, error = "stopped", None
    try:
        summary = run_government(client, controller, on_day=day, on_reflect=reflect)
        status = "finished"
        return summary
    except BaseException as e:  # 包括 Ctrl+C：中途停止也要留下紀錄
        error = f"{type(e).__name__}: {e}"
        raise
    finally:
        log.sync_llm_calls(controller)  # 最後一次呼叫可能還沒送出就出錯了
        log.write_info({
            "run_id": client.run_id,
            "status": status,  # finished = 跑完；stopped = 中途停止（這個 run 作廢）
            "error": error,
            "controller": controller_name,
            "base_url": str(client.http.base_url),
            # 有換過 token 才代表經過 digiRunner；直連 world-api 時就算 .env 有帳密也是 None
            "client_id": (client.client_id or None) if client.token_requests else None,
            "token_requests": client.token_requests,
            "recovered": client.recovered,
            "days": counts["days"],
            "reflections": counts["reflections"],
            "llm_calls": log.llm_calls,
            "llm": llm_meta() if controller_name == "llm" else None,
            "ended_at": datetime.now().isoformat(timespec="seconds"),
        })
