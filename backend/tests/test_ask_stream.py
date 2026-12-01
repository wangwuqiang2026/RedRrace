"""问答 SSE 端点：`/api/ask/stream` 按真实阶段推送进度，原 `/api/ask` 契约不变。

用替身注入流水线，断言事件顺序与拒答路径的"只推送实际发生的阶段"，
不发真实检索与模型请求（与 test_ask_examples.py 的替身口径一致）。
"""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

import app.qa.router as qa_router
from app.main import app
from app.qa.schemas import AnswerOut


def _parse_sse(text: str) -> list[tuple[str, dict]]:
    """把 SSE 文本拆成 (event, data) 序列。"""
    parsed: list[tuple[str, dict]] = []
    for frame in text.strip().split("\n\n"):
        event = ""
        data = ""
        for line in frame.splitlines():
            if line.startswith("event:"):
                event = line[len("event:"):].strip()
            elif line.startswith("data:"):
                data += line[len("data:"):].strip()
        if data:
            parsed.append((event, json.loads(data)))
    return parsed


def _fake_answer(*stages: str, refusal: bool = False, deltas: tuple[str, ...] = ()):
    def fake(request, *, on_stage=None, on_delta=None):
        for key in stages:
            if on_stage is not None:
                on_stage(key)
        for text in deltas:
            if on_delta is not None:
                on_delta(text)
        return AnswerOut(
            refusal=refusal,
            refusal_reason="no_evidence" if refusal else None,
            answer="" if refusal else ("".join(deltas) or "测试答案"),
            citations=[], conflicts=[], suggestions=[], elapsed_ms=1,
        )
    return fake


def test_stream_emits_stages_then_result(monkeypatch) -> None:
    monkeypatch.setattr(
        qa_router, "answer_question",
        _fake_answer("understanding", "retrieving", "evidence", "generating", "verifying", "finalizing"),
    )
    with TestClient(app) as client:
        res = client.post("/api/ask/stream", json={"question": "辛亥革命"})

    assert res.status_code == 200
    assert "text/event-stream" in res.headers["content-type"]
    events = _parse_sse(res.text)
    assert events[0][0] == "stages"
    assert [item["key"] for item in events[0][1]] == [
        "understanding", "retrieving", "evidence", "generating", "verifying", "finalizing"
    ]
    assert [event for event, _ in events[1:-1]] == ["stage"] * 6
    assert [data["key"] for _, data in events[1:-1]] == [
        "understanding", "retrieving", "evidence", "generating", "verifying", "finalizing"
    ]
    assert [data["index"] for _, data in events[1:-1]] == list(range(6))
    assert events[-1][0] == "result"
    assert events[-1][1]["answer"] == "测试答案"


def test_stream_emits_verified_deltas_before_result(monkeypatch) -> None:
    """逐句校验通过的句子以 delta 事件先于 result 推出，供界面打字机显示。"""
    monkeypatch.setattr(
        qa_router, "answer_question",
        _fake_answer("understanding", "generating", "finalizing", deltas=("第一句。", "第二句。")),
    )
    with TestClient(app) as client:
        res = client.post("/api/ask/stream", json={"question": "辛亥革命"})

    events = _parse_sse(res.text)
    kinds = [event for event, _ in events]
    assert [data["text"] for event, data in events if event == "delta"] == ["第一句。", "第二句。"]
    assert kinds.index("delta") < kinds.index("result")
    assert events[-1][1]["answer"] == "第一句。第二句。"


def test_refusal_path_does_not_emit_generation_stages(monkeypatch) -> None:
    monkeypatch.setattr(
        qa_router, "answer_question",
        _fake_answer("understanding", "retrieving", "evidence", "finalizing", refusal=True),
    )
    with TestClient(app) as client:
        res = client.post("/api/ask/stream", json={"question": "库外问题"})

    events = _parse_sse(res.text)
    keys = [data["key"] for event, data in events if event == "stage"]
    assert keys == ["understanding", "retrieving", "evidence", "finalizing"]
    assert "generating" not in keys
    assert "verifying" not in keys
    assert events[-1][1]["refusal"] is True


def test_original_ask_route_keeps_synchronous_contract(monkeypatch) -> None:
    monkeypatch.setattr(qa_router, "answer_question", _fake_answer("understanding"))
    with TestClient(app) as client:
        res = client.post("/api/ask", json={"question": "辛亥革命"})

    assert res.status_code == 200
    assert "text/event-stream" not in res.headers["content-type"]
    assert res.json()["answer"] == "测试答案"
