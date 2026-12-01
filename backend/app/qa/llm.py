"""阶段三 T3-4：大模型调用双实现（plan 步骤 3：在线接口 + 本地 GGUF）。

两实现共用同一 `generate(question, evidence) -> 草稿字符串` 接口，流水线只依赖该接口；
换模型（含微调模型）只需实现同一接口，不改流水线（步骤 3 末句）。
在线档复用阶段一 `extract.py` 的 OpenAI 兼容调用形态（temperature=0、`enable_thinking`
显式发送、同一超时常量口径），不另造一套 HTTP 客户端。
本地档延迟导入 `llama_cpp`，缺依赖时点名安装命令并显式报错，不隐式换档（4.13）。
"""

from __future__ import annotations

import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Protocol

import httpx

from app.core.config import Config, get_config
from app.ingestion.extract import LLM_TIMEOUT_S
from app.qa.planning import QueryPlan, build_free_prompt, build_plan_prompt, parse_plan_response
from app.qa.prompt import build_prompt


class QaModel(Protocol):
    name: str

    def generate(self, question: str, evidence: list[Any]) -> str: ...

    def generate_stream(
        self, question: str, evidence: list[Any], on_chunk: Callable[[str], None],
    ) -> str: ...

    def plan(self, question: str) -> QueryPlan | None: ...

    def generate_free(self, question: str) -> str: ...


class OnlineQaModel:
    """在线 OpenAI 兼容 `chat/completions`（配置 `llm_*` 三项）。"""

    name = "online"

    def __init__(self, config: Config | None = None, *, transport: Any | None = None):
        cfg = config if config is not None else get_config()
        missing = [
            name
            for name, value in (
                ("LLM_API_KEY", cfg.llm_api_key),
                ("LLM_BASE_URL", cfg.llm_base_url),
                ("LLM_MODEL", cfg.llm_model),
            )
            if not str(value or "").strip()
        ]
        if missing:
            raise RuntimeError(
                "QaModel 在线档缺少必需配置：" + "、".join(missing) + "。请补齐 backend/.env"
                "（参考 .env.example）；无 key 环境请显式改用本地档，生成后端不会自动切换（4.13）。"
            )
        self.cfg = cfg
        self._transport = transport

    def generate(self, question: str, evidence: list[Any]) -> str:
        prompt = build_prompt(question, evidence)
        with httpx.Client(transport=self._transport, timeout=LLM_TIMEOUT_S) as client:
            response = client.post(
                f"{self.cfg.llm_base_url.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {self.cfg.llm_api_key}"},
                json={
                    "model": self.cfg.llm_model,
                    "temperature": 0,
                    # 与 extract.py 同款：供应商缺省开推理会拖慢并扰动 JSON，显式发送 False（007 五）。
                    "enable_thinking": bool(self.cfg.llm_enable_thinking),
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
        response.raise_for_status()
        payload = response.json()
        return str(payload["choices"][0]["message"]["content"])

    def generate_stream(
        self, question: str, evidence: list[Any], on_chunk: Callable[[str], None],
    ) -> str:
        """两条请求并行：流式帧只做快速预览，返回值是完整的非流式答案。

        实测 dashscope 的流式会在中途返回 `data_inspection_failed` 并截断正文，
        同一问题同步请求却完整。首字延迟由「等完整生成」降为「等第一帧」：
        流式增量回调给 on_chunk 供界面打字机预览，非流式结果作为返回值，
        由 pipeline 重新校验后作为最终 AnswerOut（前端拿到 result 会覆盖预览）。
        预览失败只是没有打字过程，不影响答案完整性。
        """
        prompt = build_prompt(question, evidence)
        url = f"{self.cfg.llm_base_url.rstrip('/')}/chat/completions"
        headers = {"Authorization": f"Bearer {self.cfg.llm_api_key}"}

        def preview() -> None:
            try:
                with (
                    httpx.Client(transport=self._transport, timeout=LLM_TIMEOUT_S) as client,
                    client.stream("POST", url, headers=headers, json={
                        "model": self.cfg.llm_model,
                        "temperature": 0,
                        "enable_thinking": bool(self.cfg.llm_enable_thinking),
                        "stream": True,
                        "messages": [{"role": "user", "content": prompt}],
                    }) as response,
                ):
                    response.raise_for_status()
                    for line in response.iter_lines():
                        if not line.startswith("data:"):
                            continue
                        payload_text = line[len("data:"):].strip()
                        if not payload_text or payload_text == "[DONE]":
                            continue
                        try:
                            frame = json.loads(payload_text)
                        except (json.JSONDecodeError, UnicodeDecodeError):
                            continue  # 审核错误帧等非标准 JSON 直接跳过，不打断预览
                        choices = frame.get("choices") or []
                        if not choices:
                            continue
                        content = (choices[0].get("delta") or {}).get("content")
                        if isinstance(content, str) and content:
                            on_chunk(content)
            except Exception:  # noqa: BLE001 预览失败不能影响完整答案
                return

        with ThreadPoolExecutor(max_workers=2) as pool:
            full_future = pool.submit(self.generate, question, evidence)
            preview_future = pool.submit(preview)
            full = full_future.result()
            preview_future.result()  # 等预览线程收尾，避免残留线程持有 transport
        return full

    def plan(self, question: str) -> QueryPlan | None:
        """检索前的轻量决策：要不要查库 + 收敛后的检索词。

        失败返回 None 而不是抛异常：规划只是检索提示，任何故障都应回退到原句检索，
        不能让问答挂掉，更不能把「规划失败」误读成「不需要检索」。
        """
        prompt = build_plan_prompt(question)
        try:
            with httpx.Client(transport=self._transport, timeout=LLM_TIMEOUT_S) as client:
                response = client.post(
                    f"{self.cfg.llm_base_url.rstrip('/')}/chat/completions",
                    headers={"Authorization": f"Bearer {self.cfg.llm_api_key}"},
                    json={
                        "model": self.cfg.llm_model,
                        "temperature": 0,
                        "enable_thinking": False,  # 规划只要短 JSON，开推理会拖慢并扰动格式
                        "messages": [{"role": "user", "content": prompt}],
                    },
                )
            response.raise_for_status()
            text = str(response.json()["choices"][0]["message"]["content"])
        except Exception:  # noqa: BLE001  同上：规划不可用一律回退
            return None
        return parse_plan_response(text)

    def generate_free(self, question: str) -> str:
        """模型决定不查库时的通用回答：换提示词，不走证据约束那条链。"""
        prompt = build_free_prompt(question)
        with httpx.Client(transport=self._transport, timeout=LLM_TIMEOUT_S) as client:
            response = client.post(
                f"{self.cfg.llm_base_url.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {self.cfg.llm_api_key}"},
                json={
                    "model": self.cfg.llm_model,
                    "temperature": 0,
                    "enable_thinking": bool(self.cfg.llm_enable_thinking),
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
        response.raise_for_status()
        return str(response.json()["choices"][0]["message"]["content"])


class LocalQaModel:
    """本地 GGUF 模型兜底档：需 `llama-cpp-python`，本阶段不安装、不下载权重（8.3）。"""

    name = "local"

    def __init__(self, config: Config | None = None, *, loader: Any | None = None):
        self.cfg = config if config is not None else get_config()
        if loader is None:
            try:
                from llama_cpp import Llama
            except ImportError as exc:
                raise ImportError(
                    "本地问答档需要可选依赖 llama-cpp-python：请执行 pip install llama-cpp-python"
                    " 并自行取得 GGUF 权重（本阶段不下载，规范 8.3）。无依赖时请显式改用在线档，"
                    "生成后端不会自动切换（4.13）。"
                ) from exc
            self._loader: Any = Llama
        else:
            self._loader = loader

    def generate(self, question: str, evidence: list[Any]) -> str:
        prompt = build_prompt(question, evidence)
        model = self._loader(model_path=self.cfg.llm_model)
        result = model.create_completion(prompt, temperature=0, max_tokens=1024)
        return str(result["choices"][0]["text"])

    def generate_stream(
        self, question: str, evidence: list[Any], on_chunk: Callable[[str], None],
    ) -> str:
        """本地档无增量接口：一次性生成后整体回调一次（契约形状对齐在线档）。"""
        answer = self.generate(question, evidence)
        if answer:
            on_chunk(answer)
        return answer

    def plan(self, question: str) -> QueryPlan | None:
        model = self._loader(model_path=self.cfg.llm_model)
        result = model.create_completion(build_plan_prompt(question), temperature=0, max_tokens=256)
        return parse_plan_response(str(result["choices"][0]["text"]))

    def generate_free(self, question: str) -> str:
        model = self._loader(model_path=self.cfg.llm_model)
        result = model.create_completion(build_free_prompt(question), temperature=0, max_tokens=1024)
        return str(result["choices"][0]["text"])


def build_qa_model(config: Config | None = None, **kwargs: Any) -> QaModel:
    """按 `llm_backend` 显式选档；无 key / 无依赖时各档自己大声失败，不做隐式换档。"""
    cfg = config if config is not None else get_config()
    if cfg.llm_backend == "online":
        return OnlineQaModel(cfg, **kwargs)
    if cfg.llm_backend == "local":
        return LocalQaModel(cfg, **kwargs)
    raise RuntimeError(f"未知的 llm_backend={cfg.llm_backend!r}（合法值 online / local，4.13）")
