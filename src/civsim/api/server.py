"""world-api：把模擬引擎包成 HTTP 服務，註冊到 digiRunner 後面。

啟動：civsim serve --config configs/baseline.yaml（世界的紀錄寫進 runs/<config 名稱>/<run_id>/）
文件：http://localhost:8000/docs

/world/*   給前端視覺化讀取（前端在另一個 repo：TPIBBB/tpi_frontend），只能讀，不能推進世界
/runs/*    給政府 client 呼叫（api/government.py，格式見 docs/api.md）

平民在 world-api 內部計算，不走 API。政府的路徑是 lockstep：政府每送一次決策，世界就前進一天；
世界只會因為政府的決策前進（原本的 POST /admin/step 已停用，見 docs/api.md 的 D9）。

⚠️ /world/disasters 是天災時間表，不能開放給政府的 client（政府不能事先知道天災何時發生）。

前端允許的來源由環境變數 CIVSIM_CORS_ORIGINS 設定（逗號分隔），預設為 Vite 開發伺服器。

負責人：digiRunner 整合組 / 前端組（/world/*）。
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from civsim.api.government import ApiError, create_government_router
from civsim.config import SimConfig
from civsim.models import Event
from civsim.storage import JsonlRecorder
from civsim.world import SimulationEngine


def new_run_id() -> str:
    """日期-時間-4 個隨機字元，例如 20261129-025011-a3f9。

    匯出 digiRunner 的存取紀錄時用 run_id 找紀錄，所以不同的 run 絕對不能同名。原本只有「日期-4 個字元」，
    同一天每兩個 run 就有 65,536 分之一的機率撞到（2026-11-29 真的撞到過），所以加上時間。
    """
    return f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4]}"


class DailyFlushRecorder(JsonlRecorder):
    """API 模式用的紀錄器：每記完一天（或一次天災報告、一版記憶）就寫進檔案。

    檔案平常會先放在記憶體的緩衝區，關檔時才寫完。world-api 可能被直接關掉（關終端機、按垃圾桶圖示），
    那時來不及關檔，緩衝區裡的紀錄就會不見。本機模式（civsim run）不受影響，還是用 JsonlRecorder。
    """

    def record_tick(self, world, events, metrics) -> None:
        super().record_tick(world, events, metrics)
        self.flush()

    def record_disaster(self, report: dict) -> None:
        super().record_disaster(report)
        self.flush()  # 天災報告寫完後，世界會停下來等反思，可能等很久

    def record_memory(self, version: int, text: str) -> None:
        super().record_memory(version, text)
        self.flush()

    def flush(self) -> None:
        for f in self._files.values():
            f.flush()


def create_recorded_app(config: SimConfig, out_root: str | Path = "runs") -> FastAPI:
    """civsim serve 用：建立引擎與 world-api，世界的紀錄寫進 runs/<config 名稱>/<run_id>/。

    檔案和本機模式（civsim run）相同：meta.json（多了 run_id 與 run_mode）、events / metrics / citizens /
    disasters / memory.jsonl，run 跑完再寫 summary.json。沒有 summary.json 代表這個 run 沒跑完。
    政府的 LLM 呼叫在 civsim govern 那端，由 govern 寫進同一個資料夾（gateway/govern_log.py）。
    """
    from civsim.experiments.runner import run_meta
    from civsim.storage.run_dirs import api_run_dir, run_id_taken

    # 政府在 API 的另一端（civsim govern），world-api 不用自己建政府，也就不需要 LLM 的設定
    engine = SimulationEngine(config, government=None)
    # 世界建好了才建資料夾，設定有錯、開不起來時不會留下空的資料夾。建立引擎時還沒有任何東西要記錄
    run_id = new_run_id()
    while run_id_taken(run_id, out_root):  # 已經有同名的 run：換一個，不能蓋掉它的紀錄
        run_id = new_run_id()
    out = api_run_dir(out_root, config.name, run_id)
    meta = {**run_meta(config), "run_id": run_id, "run_mode": "api"}
    recorder = engine.recorder = DailyFlushRecorder(out, meta=meta)  # 每天寫進檔案，直接關掉也不會掉資料

    def finish() -> None:
        (out / "summary.json").write_text(json.dumps(engine.summary(), ensure_ascii=False, indent=2),
                                          encoding="utf-8")
        recorder.close()
        print(f"\nrun {run_id} 跑完了，世界的紀錄在 {out}")

    app = create_app(engine, run_id=run_id, on_finish=finish)
    app.state.out_dir = out
    app.state.recorder = recorder
    return app


def create_app(engine: SimulationEngine, run_id: str | None = None,
               on_finish: Callable[[], None] | None = None) -> FastAPI:
    """on_finish：run 跑完時呼叫一次（create_recorded_app 用來寫 summary.json）。"""
    app = FastAPI(title="civsim world-api")
    app.state.run_id = run_id or new_run_id()
    lock = threading.Lock()  # 同一時間只有一個請求能推進世界
    origins = os.getenv("CIVSIM_CORS_ORIGINS", "http://localhost:5173").split(",")
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET"], allow_headers=["*"])
    event_log: list[Event] = []  # 政府的路徑推進世界時寫入，GET /world/events 讀取

    @app.exception_handler(ApiError)
    def api_error(request: Request, exc: ApiError):
        return JSONResponse(status_code=exc.status_code, content={"error": exc.error, "message": exc.message})

    app.include_router(create_government_router(engine, app.state.run_id, lock, event_log, on_finish))

    @app.get("/world/state")
    def world_state():
        w = engine.world
        return {
            "tick": w.tick,
            "phase": w.phase,
            "disaster_id": w.disaster_id,
            "market": {"price": w.market.price, "customary_price": w.market.customary_price,
                       "price_cap": w.market.price_cap, "price_cap_until": w.market.price_cap_until},
            "government": asdict(w.government),
            "band": engine.band.to_dict() if engine.band else None,
            "citizens": [
                {"id": c.id, "type": c.type.value, "alive": c.alive, "food": c.food, "money": c.money,
                 "hungry_days": c.hungry_days}
                for c in w.citizens.values()
            ],
        }

    @app.get("/world/metrics")
    def world_metrics():
        return engine.history

    @app.get("/world/events")
    def world_events(since_tick: int = 0):
        return [asdict(e) for e in event_log if e.tick >= since_tick]

    @app.get("/world/disasters")
    def world_disasters():
        """天災時間表，欄位沿用引擎的 Disaster（docs/api.md 的 D10）。只開放給前端，不能給政府。"""
        return [asdict(d) for d in engine.schedule]

    return app
