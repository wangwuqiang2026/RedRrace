"""问答接口路由（阶段零F 建占位，阶段三接真流水线）。

路径 `/api/ask` 与响应模型 `AnswerOut` 在阶段零F 定死，阶段三只替换函数体，
不改路径与响应模型（契约优先于实现，全局约束 10）。

`/api/ask/stream` 是新增的 SSE 端点：跑同一条流水线，按真实阶段推送进度事件。
原 `/api/ask` 保持同步契约不变，契约测试与既有调用方不受影响。
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.qa.pipeline import answer_question
from app.qa.schemas import AnswerOut, AskRequest
from app.qa.stages import STAGES, stage_payload

router = APIRouter(prefix="/api", tags=["问答"])


@router.post("/ask", response_model=AnswerOut)
def ask(payload: AskRequest) -> AnswerOut:
    """`POST /api/ask`：跑完整流水线（检索 → 证据 → 生成 → 校验 → 出处）。"""
    return answer_question(payload)


def _sse(event: str, data: Any) -> str:
    """拼一帧 Server-Sent Event；data 必须可 JSON 序列化。"""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/ask/stream")
async def ask_stream(payload: AskRequest) -> StreamingResponse:
    """`POST /api/ask/stream`：同一条流水线，按真实阶段推送进度。

    事件顺序：`stages`（全量阶段定义）→ 若干 `stage`（只推送实际发生的阶段）
    → 若干 `delta`（逐句通过三层校验的答案文本，供界面打字机显示）
    → `result`（AnswerOut）或 `error`。拒答路径不会推送生成/校验阶段，也没有 delta。
    """
    queue: asyncio.Queue[tuple[str, Any]] = asyncio.Queue()
    loop = asyncio.get_running_loop()

    def put(kind: str, data: Any) -> None:
        # 流水线跑在 worker 线程，切回事件循环线程投递，避免跨线程触碰 asyncio 原语。
        loop.call_soon_threadsafe(queue.put_nowait, (kind, data))

    def emit(stage: str) -> None:
        put("stage", stage_payload(stage))

    def run() -> None:
        def on_delta(text: str) -> None:
            # 只推送已通过三层校验的句子（pipeline 保证），界面据此打字机显示。
            put("delta", {"text": text})

        try:
            answer = answer_question(payload, on_stage=emit, on_delta=on_delta)
        except Exception:  # noqa: BLE001  内部错误不越过 SSE 边界（§5.4 降级矩阵）
            # 给界面一个可重试的通用错误，不暴露内部细节。
            put("error", {"message": "问答工具暂时不可用，请稍后重试"})
        else:
            put("result", answer.model_dump(mode="json"))
        finally:
            put("done", None)

    # 流水线是同步阻塞的，放到 worker 线程；事件循环只负责把队列事件写成流。
    asyncio.create_task(asyncio.to_thread(run))

    async def events() -> AsyncIterator[str]:
        yield _sse("stages", [
            {"index": index, "key": key, "label": label}
            for index, (key, label) in enumerate(STAGES)
        ])
        while True:
            kind, data = await queue.get()
            if kind == "done":
                break
            yield _sse(kind, data)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
