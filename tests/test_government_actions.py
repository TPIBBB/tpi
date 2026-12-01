import random

import pytest

from civsim.config import GovernmentConfig, SimConfig
from civsim.models import CitizenType
from civsim.world.government import GovernmentActionType as T
from civsim.world.government import GovernmentDecision, hungry_by_type, settle, validate
from civsim.world.setup import create_world

CFG = GovernmentConfig()


@pytest.fixture
def world():
    return create_world(SimConfig(), random.Random(0))


def d(type_, **params):
    return GovernmentDecision(type_, params)


@pytest.mark.parametrize("decision", [
    d(T.DISTRIBUTE_FOOD, qty_per_person="many"),
    d(T.DISTRIBUTE_FOOD, qty_per_person=-1),
    d(T.DISTRIBUTE_FOOD, qty_per_person=float("nan")),
    d(T.COLLECT_TAX, rate=1.5),
    d(T.SEIZE_FOOD, rate=0.5, target_type="aliens"),
    d(T.PRICE_CAP, price=5, duration=2.5),
    d(T.PRICE_CAP, good="wood", price=5, duration=2),
    d(T.IMPORT_FOOD, qty=CFG.max_import_per_day + 1),
    d(T.EXECUTE_CITIZEN, target="nobody"),
    d(T.ISSUE_CURRENCY),
])
def test_rejects_bad_params(world, decision):
    assert validate(world, decision, CFG) is not None


def test_distribute_food_checks_and_uses_reserve(world):
    n = len(world.living())
    world.government.food_reserve = n * 2 - 1
    assert "儲備不足" in validate(world, d(T.DISTRIBUTE_FOOD, qty_per_person=2), CFG)
    world.government.food_reserve = n * 2
    assert validate(world, d(T.DISTRIBUTE_FOOD, qty_per_person=2), CFG) is None
    settle(world, d(T.DISTRIBUTE_FOOD, qty_per_person=2), CFG)
    assert world.government.food_reserve == pytest.approx(0)


def test_only_hungry_targets_hungry_citizens(world):
    hungry = next(iter(world.citizens.values()))
    hungry.hungry_days = 1
    food = hungry.food
    event = settle(world, d(T.DISTRIBUTE_FOOD, qty_per_person=3, only_hungry=True), CFG)
    assert event.payload["recipients"] == 1 and hungry.food == food + 3


def test_cash_transfer_and_tax(world):
    budget = world.government.budget
    selfs = [c for c in world.living() if c.type == CitizenType.PRODUCER_SELF]
    event = settle(world, d(T.CASH_TRANSFER, per_person=1), CFG)
    traders = len(world.living()) - len(selfs)  # 自耕農不買賣，不會領到錢
    assert event.payload["recipients"] == traders and all(c.money == 0 for c in selfs)
    assert world.government.budget == pytest.approx(budget - traders)
    money = sum(c.money for c in world.living())
    settle(world, d(T.COLLECT_TAX, rate=0.1), CFG)
    assert sum(c.money for c in world.living()) == pytest.approx(money * 0.9)


def test_cash_transfer_rejects_types_that_do_not_trade(world):
    reason = validate(world, d(T.CASH_TRANSFER, per_person=1, target_type="producer_self"), CFG)
    assert reason == "producer_self 不在市場買賣，拿到錢也不會買糧"
    assert validate(world, d(T.CASH_TRANSFER, per_person=1, target_type="dependent"), CFG) is None


def test_cash_rejection_when_only_non_traders_are_hungry(world):
    make_hungry(world, CitizenType.PRODUCER_SELF, 2)
    reason = validate(world, d(T.CASH_TRANSFER, per_person=1, only_hungry=True), CFG)
    assert reason == ("沒有符合條件的平民：only_hungry=true，但挨餓的人都不在市場買賣，發錢只發給會買賣的人"
                      "（目前挨餓的：producer_self 2 人）")
    assert validate(world, d(T.DISTRIBUTE_FOOD, qty_per_person=1, only_hungry=True), CFG) is None  # 發糧照樣發得到


def test_issue_currency_raises_customary_price(world):
    before = world.market.customary_price
    settle(world, d(T.ISSUE_CURRENCY, amount=world.market.initial_money), CFG)
    assert world.market.customary_price == pytest.approx(before * 2)


def test_seize_food_by_type(world):
    selfs = [c for c in world.living() if c.type == CitizenType.PRODUCER_SELF]
    total = sum(c.food for c in selfs)
    reserve = world.government.food_reserve
    settle(world, d(T.SEIZE_FOOD, rate=0.5, target_type="producer_self"), CFG)
    assert world.government.food_reserve == pytest.approx(reserve + total / 2)


def test_execute_citizen(world):
    target = next(iter(world.citizens))
    settle(world, d(T.EXECUTE_CITIZEN, target=target), CFG)
    assert not world.citizens[target].alive and world.deaths == 1
    assert validate(world, d(T.EXECUTE_CITIZEN, target=target), CFG) is not None


def test_import_costs_premium(world):
    budget = world.government.budget
    settle(world, d(T.IMPORT_FOOD, qty=10), CFG)
    assert world.government.budget == pytest.approx(budget - 10 * world.market.customary_price * CFG.import_premium)


def test_price_cap_duration(world):
    world.tick = 3
    settle(world, d(T.PRICE_CAP, price=4, duration=2), CFG)
    assert world.market.price_cap == 4 and world.market.price_cap_until == 4


def make_hungry(world, type_, n):
    for c in [c for c in world.living() if c.type == type_][:n]:
        c.hungry_days = 1


def test_hungry_by_type_lists_every_type(world):
    make_hungry(world, CitizenType.DEPENDENT, 3)
    counts = hungry_by_type(world)
    assert set(counts) == {t.value for t in CitizenType}
    assert counts["dependent"] == 3 and sum(counts.values()) == 3


def test_rejection_says_which_condition_and_who_is_hungry(world):
    """正式實驗 1 的 C 組：只說「沒有符合條件的平民」，政府看不出挨餓的其實是 dependent，同一個錯誤重犯了五次天災。"""
    make_hungry(world, CitizenType.DEPENDENT, 5)
    reason = validate(world, d(T.CASH_TRANSFER, per_person=10, only_hungry=True, target_type="consumer"), CFG)
    assert reason.startswith("沒有符合條件的平民：")  # 開頭不變，舊的分析照樣分得出這一類
    assert "target_type=consumer" in reason and "挨餓的 consumer 有 0 人" in reason
    assert "目前挨餓的：dependent 5 人" in reason
    # 指定對了就會通過
    assert validate(world, d(T.CASH_TRANSFER, per_person=10, only_hungry=True, target_type="dependent"), CFG) is None


def test_rejection_when_nobody_is_hungry(world):
    reason = validate(world, d(T.DISTRIBUTE_FOOD, qty_per_person=1, only_hungry=True), CFG)
    assert reason == "沒有符合條件的平民：only_hungry=true，但目前沒有人挨餓"
