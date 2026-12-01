"""流式只做快速预览，最终答案必须取完整生成结果。

实测：dashscope 流式会在中途返回 `data_inspection_failed` 并截断正文，同一问题
同步请求完整返回。因此让两条请求并行：流式负责尽快出字（打字机预览），
非流式负责完整答案；pipeline 用完整答案重新校验后作为最终 AnswerOut。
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


def test_generate_stream_preview_and_full_result_can_differ():
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if body.get("stream"):
            frame = {"choices": [{"delta": {"content": "预览半句"}}]}
            sse = f"data: {json.dumps(frame)}\n\ndata: [DONE]\n\n"
            return httpx.Response(200, text=sse, headers={"content-type": "text/event-stream"})
        return httpx.Response(200, json={"choices": [{"message": {"content": "完整回答[1]。"}}]})

    model = OnlineQaModel(_cfg(), transport=httpx.MockTransport(handler))
    chunks: list[str] = []
    got = model.generate_stream("某校何时创设？", [], lambda c: chunks.append(c))

    assert "".join(chunks) == "预览半句", "流式回调负责快速预览"
    assert got == "完整回答[1]。", "返回值必须是完整生成结果，供最终校验使用"
