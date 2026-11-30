"""API 模式的紀錄：civsim serve 寫世界的紀錄、civsim govern 寫政府端的紀錄，同一個 run 放在同一個資料夾。"""

import json
import re

import pytest

pytest.importorskip("fastapi")
import httpx
from fastapi.testclient import TestClient

from civsim.agents.llm_client import LLMCall
from civsim.api import server
from civsim.api.server import create_app, create_recorded_app
from civsim.gateway.access_log import check_run_id
from civsim.gateway.client import HttpWorldClient, RunInvalid, run_government
from civsim.gateway.govern_log import run_and_record
from civsim.storage.run_dirs import find_run_dir
from civsim.world import SimulationEngine


class FakeLLMGov:
    """會留下 LLM 呼叫紀錄（calls）的假政府：每天決策一次、每次天災反思一次。"""

    def __init__(self):
        self.calls = []

    def decide(self, obs):
        self.calls.append(LLMCall(obs.tick, "gov", "test", "fake", True, "每天"))
        return []

    def reflect(self, report, memory):
        self.calls.append(LLMCall(report["window_end"], "gov", "test", "fake", True, "反思"))
        return f"# 天災 {report['disaster_id']} 的教訓"


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_serve_and_govern_write_one_folder(tmp_path, small_config):
    app = create_recorded_app(small_config, tmp_path)
    out = app.state.out_dir
    assert out == tmp_path / small_config.name / app.state.run_id
    meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
    assert meta["run_id"] == app.state.run_id and meta["run_mode"] == "api" and "git" in meta
    assert not (out / "summary.json").exists()  # 還沒跑完

    gov = FakeLLMGov()
    client = HttpWorldClient(http=TestClient(app), backoff=0)
    summary = run_and_record(client, gov, "fake", find_run_dir(app.state.run_id, tmp_path))

    ticks, disasters = small_config.total_ticks, summary["reflections"]
    assert disasters == 2 and summary["days"] == ticks
    # 世界的紀錄（world-api 寫的）
    assert len(lines(out / "metrics.jsonl")) == ticks
    assert len(lines(out / "disasters.jsonl")) == disasters
    assert [m["version"] for m in lines(out / "memory.jsonl")] == [1, 2]
    assert len(json.loads((out / "summary.json").read_text(encoding="utf-8"))["reports"]) == disasters
    # 政府端的紀錄（govern 寫的）：每天一次決策 + 每次天災一次反思，一筆都沒少
    calls = lines(out / "llm_calls.jsonl")
    assert len(calls) == len(gov.calls) == ticks + disasters
    assert [c["trigger"] for c in calls].count("反思") == disasters
    info = json.loads((out / "government.json").read_text(encoding="utf-8"))
    assert info["status"] == "finished" and info["error"] is None
    assert info["days"] == ticks and info["reflections"] == disasters and info["llm_calls"] == len(calls)
    assert info["client_id"] is None and info["token_requests"] == 0  # 直連，沒經過 digiRunner
    assert info["llm"] is None  # controller 不是 llm


def test_world_records_reach_the_file_every_day(tmp_path, small_config):
    """world-api 可能被直接關掉（關終端機、按垃圾桶），所以每跑完一天就要寫進檔案，不能等到最後關檔。"""
    app = create_recorded_app(small_config, tmp_path)
    out = app.state.out_dir
    client = HttpWorldClient(http=TestClient(app), backoff=0)
    for tick in range(3):
        client.submit(tick, [])
    assert len(lines(out / "metrics.jsonl")) == 3  # 還沒關檔，就已經讀得到這 3 天
    assert len(lines(out / "citizens.jsonl")) == 3 * small_config.n_citizens

    tick = 3
    while client.submit(tick, [])["status"] != "awaiting_reflection":
        tick += 1
    assert len(lines(out / "disasters.jsonl")) == 1  # 停下來等反思時，天災報告已經在檔案裡


def test_finish_callback_runs_once(small_config):
    finished = []
    engine = SimulationEngine(small_config, government=None)
    server = TestClient(create_app(engine, run_id="r1", on_finish=lambda: finished.append(engine.world.tick)))
    run_government(HttpWorldClient(http=server, backoff=0), FakeLLMGov())
    server.get("/runs")
    assert finished == [small_config.total_ticks]


def test_finish_callback_error_does_not_fail_the_request(small_config):
    """世界已經前進了，寫紀錄失敗不能讓政府以為最後一天沒送到。"""
    def broken():
        raise OSError("磁碟滿了")

    engine = SimulationEngine(small_config, government=None)
    client = HttpWorldClient(http=TestClient(create_app(engine, run_id="r1", on_finish=broken)), backoff=0)
    assert run_government(client, FakeLLMGov())["days"] == small_config.total_ticks


def test_stopped_run_is_recorded(tmp_path, small_config):
    """跑到一半 world-api 連不上：已經花掉的 LLM 呼叫都要寫出來，government.json 標成中途停止。"""
    app = create_recorded_app(small_config, tmp_path)
    server = TestClient(app)
    sent = []

    def handler(request):
        sent.append(request)
        if len(sent) > 12:
            raise httpx.ConnectError("連不上", request=request)
        r = server.request(request.method, request.url.raw_path.decode(), content=request.content,
                           headers={"content-type": request.headers.get("content-type", "")})
        return httpx.Response(r.status_code, content=r.content, headers={"content-type": "application/json"})

    http = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://digirunner")
    gov = FakeLLMGov()
    with pytest.raises(RunInvalid):
        run_and_record(HttpWorldClient(http=http, backoff=0, max_retries=0), gov, "fake", app.state.out_dir)

    out = app.state.out_dir
    info = json.loads((out / "government.json").read_text(encoding="utf-8"))
    assert info["status"] == "stopped" and info["error"].startswith("RunInvalid")
    assert len(lines(out / "llm_calls.jsonl")) == len(gov.calls) == info["llm_calls"]
    assert info["days"] < len(gov.calls)  # 最後一次呼叫還沒送出就斷線，也有寫出來
    assert not (out / "summary.json").exists()


def test_finished_run_keeps_old_government_record(tmp_path, small_config):
    app = create_recorded_app(small_config, tmp_path)
    out = app.state.out_dir
    client = HttpWorldClient(http=TestClient(app), backoff=0)
    run_and_record(client, FakeLLMGov(), "fake", out)
    before = (out / "government.json").read_text(encoding="utf-8")
    assert run_and_record(client, FakeLLMGov(), "fake", out)["days"] == 0  # 再跑一次：已經跑完，沒事可做
    assert (out / "government.json").read_text(encoding="utf-8") == before


def test_run_id_has_time_and_is_safe_for_export():
    run_id = server.new_run_id()
    assert re.fullmatch(r"\d{8}-\d{6}-[0-9a-f]{4}", run_id)
    check_run_id(run_id)  # 匯出存取紀錄時接受這個格式


def test_new_run_never_reuses_an_existing_run_id(tmp_path, small_config, monkeypatch):
    """抽到的 run_id 已經有資料夾（不管是哪份設定檔的）就換一個，不能蓋掉舊的紀錄。"""
    (tmp_path / "group_b" / "20261129-000000-e7cd").mkdir(parents=True)
    ids = iter(["20261129-000000-e7cd", "20261129-000000-a572"])
    monkeypatch.setattr(server, "new_run_id", lambda: next(ids))
    app = server.create_recorded_app(small_config, tmp_path)
    assert app.state.run_id == "20261129-000000-a572"
    assert list((tmp_path / "group_b" / "20261129-000000-e7cd").iterdir()) == []  # 舊的沒被動到


def test_find_run_dir(tmp_path):
    assert find_run_dir("r1", tmp_path / "沒有這個資料夾") is None
    assert find_run_dir("r1", tmp_path) is None
    (tmp_path / "group_a" / "r1").mkdir(parents=True)
    (tmp_path / "group_b" / "r2").mkdir(parents=True)
    assert find_run_dir("r1", tmp_path) == tmp_path / "group_a" / "r1"
    (tmp_path / "group_b" / "r1").mkdir()
    with pytest.raises(ValueError, match="好幾個"):
        find_run_dir("r1", tmp_path)
