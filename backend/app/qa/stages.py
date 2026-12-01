"""问答流水线的阶段清单：SSE 事件与前端步骤条共用同一份有序定义。

阶段顺序必须与 `app/qa/pipeline.py` 中 `on_stage` 的调用顺序一致：
拒答路径只推送实际发生的阶段，前端不得自行假定「一定会走到生成/校验」。
"""

from __future__ import annotations

STAGES: tuple[tuple[str, str], ...] = (
    ("understanding", "正在理解问题"),
    ("retrieving", "正在查询知识库"),
    ("evidence", "正在比对来源与引文"),
    ("generating", "正在生成回答"),
    ("verifying", "正在校验引用与出处"),
    ("finalizing", "正在整理结果"),
)

STAGE_INDEX = {key: index for index, (key, _) in enumerate(STAGES)}


def stage_payload(key: str) -> dict[str, object]:
    """把阶段键转成前端可直接渲染的事件负载（含序号与中文标签）。"""
    index = STAGE_INDEX[key]
    return {"index": index, "key": key, "label": STAGES[index][1]}
