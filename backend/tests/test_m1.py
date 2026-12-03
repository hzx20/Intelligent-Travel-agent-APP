"""M1 需求澄清模块的离线合成模型响应测试。

验收标准（对应规划文档）：
  1. 模型返回目的地但缺天数时，应用仍追问
  2. 模型返回补充信息后，应用正确合并并放行
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # backend/

from app.services import clarify  # noqa: E402
from test_trip_ai_schema import run_immediate


def test_missing_days_should_ask(monkeypatch):
    """场景1：信息不全应追问（对应 Node 场景1）"""
    async def fake_chat(messages, temperature):
        assert '我想去成都玩' in messages[-1]['content'] and temperature == 0.2
        return json.dumps({'collected': {'destination': '成都'}, 'missing': [], 'question': '想玩几天？'})
    monkeypatch.setattr(clarify, 'chat', fake_chat)
    r1 = run_immediate(clarify.clarify_turn([], "我想去成都玩"))
    assert r1["done"] is False, "缺天数时 done 应为 False"
    assert r1["question"], "应有追问文案"
    assert "成都" in str(r1["collected"].get("destination", "")), "目的地应被识别为成都"


def test_complete_info_should_pass(monkeypatch):
    """场景2：补齐后应放行（对应 Node 场景2）"""
    async def fake_chat(messages, temperature):
        assert '成都' in messages[-1]['content'] and '10月1日到3日' in messages[-1]['content']
        assert messages[1]['content'] == '我想去成都玩' and temperature == 0.2
        return json.dumps({'collected': {'days': 3, 'party': '2大1小'}, 'missing': ['destination'], 'question': '还有问题吗？'}, ensure_ascii=False)
    monkeypatch.setattr(clarify, 'chat', fake_chat)
    r2 = run_immediate(
        clarify.clarify_turn(
            [
                {"role": "user", "content": "我想去成都玩"},
                {"role": "assistant", "content": "请问玩几天？"},
            ],
            "10月1日到3日共3天，2大1小，预算3000，带娃要悠闲，爱熊猫",
            {"destination": "成都"},
        )
    )
    assert r2["done"] is True, "信息齐全时 done 应为 True"
    assert r2['missing'] == [] and r2['question'] is None and r2['collected']['destination'] == '成都'
    assert r2["collected"].get("days") == 3, "天数应为 3"
    assert "1小" in str(r2["collected"].get("party", "")), "人数构成应含 1小"
