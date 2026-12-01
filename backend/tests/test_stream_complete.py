"""流式预览遇到上游审核错误帧时，最终答案仍要完整。

实测（2026-11-28）：dashscope qwen3.8-flash 的流式会在中途返回
`data_inspection_failed` 并截断正文，同一问题同步请求却完整返回。
因此流式帧只作打字机预览，最终 AnswerOut 取非流式完整结果。
"""

from __future__ import annotations

import json

import httpx

from app.core.config import Config
from app.qa.llm import OnlineQaModel


def _cfg() -> Config:
    return Config(
        llm_backend="online", llm_base_url="https://mock.example/v1",
        llm_api_key="sk-test-not-a-real-key", llm_model="qwen-test",
        llm_enable_thinking=False,
    )


def test_inspection_error_frame_does_not_break_final_answer():
    full = "### 背景\n- 完整的一句话[1]。"

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if body.get("stream"):
            frame = {"choices": [{"delta": {"content": "预览半句"}}]}
            error = {"error": {"code": "data_inspection_failed",
                               "message": "Output data may contain inappropriate content."}}
            sse = (f"data: {json.dumps(frame)}\n\n"
                   f"data: {json.dumps(error)}\n\n")
            return httpx.Response(200, text=sse, headers={"content-type": "text/event-stream"})
        return httpx.Response(200, json={"choices": [{"message": {"content": full}}]})

    model = OnlineQaModel(_cfg(), transport=httpx.MockTransport(handler))
    chunks: list[str] = []
    got = model.generate_stream("某校何时创设？", [], lambda c: chunks.append(c))

    assert "".join(chunks) == "预览半句", "审核错误帧之前的预览仍应推送"
    assert got == full, "最终答案必须来自完整请求，不能被审核错误截断"
