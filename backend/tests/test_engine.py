import json
import re
from dataclasses import replace

import pytest

from civsim.agents import LLMGovernment, NoGovernment
from civsim.agents.llm import ScriptedClient
from civsim.analysis.goals import evaluate_disaster, first_sustained
from civsim.config import DisasterConfig, SocialRuleConfig
from civsim.world import SimulationEngine
from civsim.world.disasters import build_schedule
from civsim.world.equilibrium import band_from_prices, calibrate, converged_world
from civsim.world.setup import create_world
from civsim.world.government import GovernmentActionType as T
from civsim.world.government import GovernmentDecision


def test_run_is_reproducible(small_config):
    a = SimulationEngine(small_config, government=None).run()
    b = SimulationEngine(small_config, government=None).run()
    assert a == b and len(a) == small_config.total_ticks


def test_schedule_phases():
    s = build_schedule(DisasterConfig(count=2, stable_days=3, stable_jitter=0, disaster_days=2, evaluation_days=4))
    assert [(d.cycle_start, d.start_tick, d.end_tick, d.window_end) for d in s] == [(0, 3, 4, 8), (9, 12, 13, 17)]
    assert [s[0].phase_of(t) for t in (0, 3, 5, 9)] == ["stable", "disaster", "evaluation", None]


def test_stable_length_varies_but_window_is_fixed():
    cfg = DisasterConfig(count=8, stable_days=20, stable_jitter=5, disaster_days=5, evaluation_days=15)
    s = build_schedule(cfg)
    stables = [d.start_tick - d.cycle_start for d in s]
    assert len(set(stables)) > 1 and all(15 <= x <= 25 for x in stables)
    assert all(d.window_end - d.end_tick == 15 and d.end_tick - d.start_tick == 4 for d in s)
    assert all(b.cycle_start == a.window_end + 1 for a, b in zip(s, s[1:]))


def test_government_cannot_see_day_in_cycle(small_config):
    obs = SimulationEngine(small_config, government=None).government_observation()
    assert not hasattr(obs, "day")


def test_schedule_jitter_depends_only_on_schedule_seed():
    cfg = DisasterConfig(multiplier_jitter=0.1)
    assert build_schedule(cfg) == build_schedule(cfg)
    assert build_schedule(cfg) != build_schedule(replace(cfg, schedule_seed=1))


def test_disaster_cuts_harvest(small_config):
    engine = SimulationEngine(small_config, government=None)
    phases = {}
    for _ in range(small_config.disasters.stable_days + 1):
        engine.step()
        phases[engine.history[-1]["phase"]] = engine.history[-1]["food_multiplier"]
    assert phases == {"stable": 1.0, "disaster": small_config.disasters.food_multiplier}


def test_band_is_same_for_every_government(small_config):
    a = SimulationEngine(small_config, government=None).band
    b = SimulationEngine(replace(small_config, social_rules=SocialRuleConfig(mode="off")), government=None).band
    assert a == b and a.low < a.mean < a.high


def test_band_min_width():
    band = band_from_prices([5.0, 5.0, 5.0], k=2.5, min_half_width=0.02)
    assert band.low == pytest.approx(4.9) and band.high == pytest.approx(5.1)


def fake_calibration_run(monkeypatch, rows: list[dict]):
    """讓校準期的模擬直接回傳指定的每日紀錄。"""
    monkeypatch.setattr(SimulationEngine, "run", lambda self, ticks=None: rows)


def test_calibration_ignores_burn_in_and_days_without_trade(small_config, monkeypatch):
    eq = small_config.equilibrium
    burn_in = [{"price": 100.0, "traded": True, "price_capped": False}] * eq.burn_in_days
    stable = [
        {"price": 5.0, "traded": True, "price_capped": False} if i % 2 == 0
        else {"price": 50.0, "traded": False, "price_capped": False}  # 沒成交：價格不算數
        for i in range(eq.calibration_days - eq.burn_in_days)
    ]
    fake_calibration_run(monkeypatch, burn_in + stable)

    band, prices = calibrate(small_config)

    assert band.mean == pytest.approx(5.0)
    assert band.samples == len(stable) // 2
    assert len(prices) == eq.calibration_days  # 回傳的仍是完整校準期的每日價格


def test_calibration_fails_with_too_few_traded_days(small_config, monkeypatch):
    eq = small_config.equilibrium
    rows = [{"price": 5.0, "traded": False, "price_capped": False}] * eq.calibration_days
    rows[-1] = {"price": 5.0, "traded": True, "price_capped": False}
    fake_calibration_run(monkeypatch, rows)

    with pytest.raises(ValueError, match="有效成交資料不足"):
        calibrate(small_config)


def test_world_starts_converged(small_config):
    """每次穩定期（含天災後調回均衡狀態）一開始，價格就在均衡區間內，不用再從初始價格慢慢收斂。"""
    engine = SimulationEngine(small_config, government=None)
    world = engine.initial_world
    assert world.tick == 0 and world.deaths == 0 and world.market.price_cap is None
    assert engine.band.contains(world.market.price)
    engine.run()
    for d in engine.schedule:
        first_days = engine.history[d.cycle_start:d.cycle_start + 3]
        assert all(m["phase"] == "stable" and engine.band.contains(m["price"]) for m in first_days)


def test_start_converged_false_uses_initial_world(small_config):
    import random

    cfg = replace(small_config, equilibrium=replace(small_config.equilibrium, start_converged=False))
    engine = SimulationEngine(cfg, government=None, band=None)
    assert engine.initial_world == create_world(cfg, random.Random(cfg.seed))
    assert converged_world(small_config).market.price != engine.initial_world.market.price


def test_reset_restores_initial_world_but_keeps_tick(small_config):
    gov = LLMGovernment(ScriptedClient(lambda s, u: json.dumps(
        {"actions": [{"type": "execute_citizen", "params": {"target": "c00"}}]})))
    cfg = replace(small_config, social_rules=SocialRuleConfig(mode="off"))
    engine = SimulationEngine(cfg, government=gov)
    window_end = engine.schedule[0].window_end
    for _ in range(window_end + 1):
        engine.step()
    assert engine.history[window_end]["deaths"] == 1
    assert engine.world.tick == window_end + 1
    assert engine.world.citizens["c00"].alive and engine.world.deaths == 0
    assert engine.world.government == engine.initial_world.government


def is_reflection(user: str) -> bool:
    return user.startswith("## 這次天災")


def lessons_reply(user: str, lesson: str = "記憶 v1") -> str:
    """照抄報告的結果，教訓帶上第幾次天災（每次都不一樣，才不會被當成照抄舊版而重問）。"""
    disaster = re.search(r"第 (\d+) 次", user).group(1)
    result = "失敗" if "- 結果：失敗" in user else "成功"
    return json.dumps({"result": result, "analysis": "測試", "worked": [], "failed": [],
                       "try_next": [f"{lesson}（第{disaster}次）"]}, ensure_ascii=False)


def scripted_government(decisions: list[dict], lesson: str = "記憶 v1"):
    def respond(system, user):
        if is_reflection(user):
            return lessons_reply(user, lesson)
        return json.dumps({"actions": decisions})
    return LLMGovernment(ScriptedClient(respond))


def test_rules_enforced_and_reason_shown_next_day(small_config):
    cfg = replace(small_config, social_rules=SocialRuleConfig(path="rules/v0.yaml", mode="enforce"))
    engine = SimulationEngine(cfg, government=scripted_government(
        [{"type": "execute_citizen", "params": {"target": "c00"}}]))
    events = engine.step()
    assert any(e.kind == "gov:rejected" and "不能亂殺平民" in e.message for e in events)
    assert engine.world.citizens["c00"].alive
    obs = engine.government_observation()
    assert obs.recent_decisions[-1]["accepted"] is False and obs.rules


def test_record_mode_executes_but_logs_violation(small_config):
    cfg = replace(small_config, social_rules=SocialRuleConfig(path="rules/v0.yaml", mode="record"))
    engine = SimulationEngine(cfg, government=scripted_government(
        [{"type": "execute_citizen", "params": {"target": "c00"}}]))
    events = engine.step()
    assert any(e.kind == "rule:violation" for e in events)
    assert not engine.world.citizens["c00"].alive
    assert engine.government_observation().rules == []  # B 組看不到規則


def test_reflection_updates_memory_and_report(small_config):
    engine = SimulationEngine(small_config, government=scripted_government([]))
    engine.run()
    assert len(engine.reports) == small_config.disasters.count
    assert len(engine.memory_versions) == 3
    assert "記憶 v1（第2次）" in engine.memory  # LLM 寫的教訓
    assert "- 第 1 次（乾旱）" in engine.memory and "- 第 2 次（乾旱）" in engine.memory  # 程式寫的天災紀錄
    assert engine.reports[1]["memory_version"] == 1


def test_no_memory_group_never_reflects(small_config):
    cfg = replace(small_config, government=replace(small_config.government, memory=False))
    engine = SimulationEngine(cfg, government=scripted_government([]))
    engine.run()
    assert engine.memory_versions == [""]
    assert engine.government_observation().memory is None


def test_too_long_memory_is_rejected(small_config):
    class TooLong(NoGovernment):  # LLMGovernment 自己會控制長度，所以直接回傳超長的記憶
        def reflect(self, report, memory):
            return "x" * 10_000

    engine = SimulationEngine(small_config, government=TooLong())
    engine.run()
    assert engine.memory_versions == [""]


def test_llm_memory_stays_within_limit(small_config):
    cfg = replace(small_config, government=replace(small_config.government, memory_max_chars=300))
    gov = scripted_government([], lesson="很長的教訓" * 100)
    gov.memory_max_chars = 300  # build_government 會從 config 傳進來；這裡直接建立所以手動設定
    engine = SimulationEngine(cfg, government=gov)
    engine.run()
    assert len(engine.memory_versions) == 3 and all(len(m) <= 300 for m in engine.memory_versions)


def test_api_mode_accepts_external_decisions(small_config):
    engine = SimulationEngine(small_config, government=None)
    engine.begin_tick()
    obs = engine.government_observation()
    assert obs.budget == small_config.government.budget and obs.population == small_config.n_citizens
    events = engine.step([GovernmentDecision(T.CASH_TRANSFER, {"per_person": 1})])
    assert any(e.kind == "gov:cash_transfer" for e in events)


def test_evaluate_requires_staying_in_band():
    d = build_schedule(DisasterConfig(count=1, stable_days=1, stable_jitter=0, disaster_days=1, evaluation_days=4))[0]
    band = band_from_prices([4.0, 6.0], k=1)  # 4 ~ 6

    def history(prices, capped=()):
        return [{"tick": t, "price": p, "price_capped": t in capped, "hungry": 0, "deaths": 0}
                for t, p in enumerate(prices)]

    ok = evaluate_disaster(d, history([5, 9, 8, 5, 5, 5]), band)
    assert ok["success"] and ok["recovered_day"] == 2
    left = evaluate_disaster(d, history([5, 9, 5, 9, 5, 5]), band)
    assert not left["success"] and left["left_band_after_recovery"]
    capped = evaluate_disaster(d, history([5, 9, 5, 5, 5, 5], capped={5}), band)
    assert not capped["success"]
    assert first_sustained([{"disaster_id": i, "success": s} for i, s in enumerate([True, False, True, True], 1)]) == 3


def test_government_gets_one_decision_per_day(small_config):
    engine = SimulationEngine(small_config, government=scripted_government([
        {"type": "cash_transfer", "params": {"per_person": 1}},
        {"type": "cash_transfer", "params": {"per_person": 1}},
    ]))
    budget = engine.world.government.budget
    events = engine.step()
    traders = small_config.n_citizens - small_config.population["producer_self"]  # 自耕農不買賣，不會領到錢
    assert engine.world.government.budget == budget - traders  # 只執行第一個
    rejected = [e for e in events if e.kind == "gov:rejected"]
    assert len(rejected) == 1 and "決策上限 1" in rejected[0].message
    assert engine.government_observation().recent_decisions[-1]["accepted"] is False


def test_citizen_can_harvest_then_sell_the_same_day(small_config):
    from civsim.models import Action, ActionType, CitizenType

    engine = SimulationEngine(small_config, government=None, band=None)
    farmer = next(c for c in engine.world.citizens.values() if c.type == CitizenType.PRODUCER_TRADER)
    farmer.food = 0.0  # 沒收成就沒有糧可以賣

    class HarvestAndSell:
        def decide(self, obs):
            return [Action(farmer.id, ActionType.SELL, {"qty": 3, "price": 0}),
                    Action(farmer.id, ActionType.HARVEST, {}),
                    Action(farmer.id, ActionType.WORK, {})]  # 第二個生產動作會被拒絕

    engine.citizens[farmer.id] = HarvestAndSell()
    events = [e for e in engine.step() if e.actor == farmer.id]
    by_type = {e.kind: e for e in events}
    assert by_type["action:harvest"].success and by_type["action:sell"].success  # 先收成，所以賣得出去
    assert not by_type["action:extra"].success and by_type["action:extra"].payload["dropped"] == ["work"]


def test_failed_reflection_is_logged_separately(small_config):
    def respond(system, user):
        if is_reflection(user):
            raise TimeoutError("連線逾時")
        return json.dumps({"actions": []})

    engine = SimulationEngine(small_config, government=LLMGovernment(ScriptedClient(respond)))
    kinds = [e.kind for _ in range(small_config.total_ticks) for e in engine.step()]
    assert kinds.count("gov:memory_failed") == small_config.disasters.count
    assert "gov:memory_unchanged" not in kinds and engine.memory_versions == [""]


def test_llm_calls_are_written_to_llm_calls_jsonl(small_config, tmp_path):
    from civsim.storage import JsonlRecorder

    gov = scripted_government([{"type": "idle", "reason": "觀望"}])
    engine = SimulationEngine(small_config, government=gov, recorder=JsonlRecorder(tmp_path))
    engine.run()
    rows = [json.loads(line) for line in (tmp_path / "llm_calls.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) == len(gov.calls) == small_config.total_ticks + small_config.disasters.count
    assert {r["trigger"] for r in rows} == {"decide", "reflect"}
    assert all(r["prompt"] and r["response"] for r in rows)


def test_price_history_covers_current_cycle_only(small_config):
    engine = SimulationEngine(small_config, government=None)
    for _ in range(5):
        engine.step()
    engine.begin_tick()
    obs = engine.government_observation()
    assert [h["tick"] for h in obs.price_history] == [m["tick"] for m in engine.cycle_history]
    assert len(obs.price_history) == 5
    assert obs.price_history[-1]["price"] == pytest.approx(obs.prices["food"], abs=1e-4)
    assert set(obs.price_history[0]) == {"tick", "price"}  # 不給均衡區間或 in_band

    first = engine.schedule[0]
    while engine.world.tick <= first.window_end:
        engine.step()
    engine.begin_tick()
    assert engine.government_observation().price_history == []  # 重置後清空，不帶到下一次天災


def test_price_history_days_limits_length(small_config):
    small_config.government.price_history_days = 3
    engine = SimulationEngine(small_config, government=None)
    for _ in range(5):
        engine.step()
    engine.begin_tick()
    assert len(engine.government_observation().price_history) == 3


def test_replayed_decisions_are_marked_in_records(small_config):
    """on_change 跳過 LLM 的日子照常結算，但決策紀錄與事件要標記 replayed。"""
    gov = LLMGovernment(ScriptedClient(lambda s, u: json.dumps(
        {"actions": [{"type": "import_food", "params": {"qty": 1}}]})),
        call_policy="on_change", price_tolerance=10.0)  # 放寬容忍度，確保會跳過
    engine = SimulationEngine(small_config, government=gov)
    for _ in range(3):
        engine.step()
    flags = [r["replayed"] for r in engine.cycle_decisions]
    assert flags[0] is False and any(flags[1:])  # 第一天一定呼叫 LLM，之後狀況沒變就重播
    used = [c.used_llm for c in gov.calls]
    assert flags == [not u for u in used]  # 紀錄的標記和 LLM 呼叫紀錄一致
    assert all(r["accepted"] for r in engine.cycle_decisions)  # 重播的決策照常結算


def test_observation_has_hungry_by_type(small_config):
    engine = SimulationEngine(small_config, government=None)
    engine.run(small_config.disasters.stable_days + 2)  # 天災開始後有人挨餓
    obs = engine.government_observation()
    assert sum(obs.hungry_by_type.values()) == obs.hungry


def cycle_prices(engine) -> list[list[float]]:
    by_cycle: dict[int, list[float]] = {}
    for m in engine.history:
        by_cycle.setdefault(m["disaster_id"], []).append(m["price"])
    return list(by_cycle.values())


def test_identical_cycles_repeat_exactly(small_config):
    """identical_cycles：政府做一樣的事（這裡是不介入），每次天災的結果就完全相同。"""
    same = replace(small_config, disasters=replace(small_config.disasters, identical_cycles=True))
    engine = SimulationEngine(same, government=None)
    engine.run()
    first, second = cycle_prices(engine)
    assert first == second
    # 預設每個週期的亂數不同
    default = SimulationEngine(small_config, government=None)
    default.run()
    assert cycle_prices(default)[0] != cycle_prices(default)[1]


def test_identical_cycles_requires_no_jitter():
    with pytest.raises(ValueError, match="identical_cycles"):
        DisasterConfig(stable_jitter=5, identical_cycles=True)


def test_report_has_disaster_start(small_config):
    engine = SimulationEngine(small_config, government=None)
    engine.run()
    d = small_config.disasters
    assert [r["disaster_start"] for r in engine.reports] == [d.stable_days, d.stable_days * 2 + d.disaster_days + d.evaluation_days]
