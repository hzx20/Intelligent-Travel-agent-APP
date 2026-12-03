"""M2 行程生成模块的离线合成模型响应测试。

检查多组需求经合成响应生成后，天数、每日安排、预算和交通字段归一化。
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # backend/

from app.services import itinerary  # noqa: E402
from test_trip_ai_schema import run_immediate

CASES = [
    (
        "成都 3 天亲子悠闲",
        {"destination": "成都", "days": 3, "dates": "10月1日-3日", "party": "2大1小", "budget": 3000, "pace": "悠闲", "preferences": "带5岁小孩"},
    ),
    (
        "杭州 2 天周末",
        {"destination": "杭州", "days": 2, "party": "2人", "budget": 1500, "pace": "中等"},
    ),
    (
        "北京 1 天紧凑",
        {"destination": "北京", "days": 1, "party": "1人", "pace": "紧凑"},
    ),
]


@pytest.mark.parametrize("name,req", CASES, ids=[c[0] for c in CASES])
def test_generate_itinerary(name, req, monkeypatch):
    calls = []
    async def fake_chat(messages, **kwargs):
        calls.append(messages)
        assert req['destination'] in messages[1]['content']
        days = [{'day': day, 'reason': '按区域安排',
                 'timing': {'walk_min': 20, 'ride_min': 40, 'wait_min': 10, 'total_min': 999}, 'items': [
            {'time': t, 'poi': f"{req['destination']}测试地点{day}-{n}", 'type': '景点',
             'cost_category': '门票', 'cost_estimate': 10}
            for n, t in enumerate(('09:00', '13:00', '16:00'), 1)]}
            for day in range(1, req['days'] + 1)]
        return json.dumps({'title': '合成行程', 'days': days, 'budget_format': 'items_and_additions_v1',
                           'additional_costs': [], 'alternatives': [{'option': '按区域游览', 'chosen': True}],
                           'decision_basis': ['减少往返']}, ensure_ascii=False)
    monkeypatch.setattr(itinerary, 'chat', fake_chat)
    it = run_immediate(itinerary.generate_itinerary(req))
    assert len(calls) == 1
    assert it.get("title"), "应有标题"
    assert isinstance(it.get("days"), list) and len(it["days"]) == req["days"], (
        f"天数应为 {req['days']}，实际 {len(it.get('days') or [])}"
    )
    for i, d in enumerate(it["days"]):
        assert isinstance(d.get("items"), list) and len(d["items"]) >= 3, f"Day{i + 1} 安排应不少于 3 条"
        for item in d["items"]:
            assert item.get("poi"), f"Day{i + 1} {item.get('time')} 应有 poi 字段"
            assert item.get("time"), f"Day{i + 1} 应有时间"
        # 形状契约（v1.0 验收教训）：下游核实/前端只认 spots/name，缺了就是空行程
        assert d.get("spots"), f"Day{i + 1} 应有 spots（items/poi 自动转换）"
        assert all(s.get("name") for s in d["spots"]), f"Day{i + 1} spots 每项应有 name"
    assert it.get("budget_summary") and "总计" in it["budget_summary"], "应有预算汇总"
    # v1.1 解说契约：推荐理由 / 方案对比 / 决策依据（界面上"为什么这么排"全靠这三项）
    assert any((d.get("reason") or "").strip() for d in it["days"]), "至少一天要有推荐理由"
    alts = it.get("alternatives") or []
    assert len(alts) >= 1 and all((a.get("option") or "").strip() for a in alts), "应给出方案对比"
    assert any(a.get("chosen") for a in alts), "方案对比要标明最终选了哪个"
    assert len(it.get("decision_basis") or []) >= 1, "应给出决策依据"
    # v1.1 出行难度 / 交通可达性 / 在途耗时（兜底后必须齐全且自洽）
    from app.services.itinerary import DIFFICULTY_LEVELS

    for i, d in enumerate(it["days"]):
        assert d["difficulty"]["level"] in DIFFICULTY_LEVELS, f"Day{i + 1} 难度等级非法"
        assert d["difficulty"]["basis"], f"Day{i + 1} 要有难度依据"
        assert (d["transit"]["modes"] or []) and d["transit"]["combo"], f"Day{i + 1} 要有交通方式与组合"
        t = d["timing"]
        assert t["total_min"] == t["walk_min"] + t["ride_min"] + t["wait_min"], "耗时合计应自洽"
        assert t['total_min'] == 70  # Derived from components, not the model's incorrect 999.
        assert 0 < t["total_min"] <= 570, f"Day{i + 1} 在途耗时应落在合理区间（实为 {t['total_min']}）"
        assert t["peak_buffer_min"] > 0, "要给高峰波动"
    tf = it["traffic"]
    assert tf["difficulty_overall"] in DIFFICULTY_LEVELS
    assert tf["total_min"] == sum(d["timing"]["total_min"] for d in it["days"]), "全程耗时 = 各天之和"
