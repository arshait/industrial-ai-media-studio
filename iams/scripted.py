"""MOCK language models for offline tests and simulations: no network, no tokens, no cost.

scripted_model(policy) is a PydanticAI FunctionModel. On every model request it asks
policy(messages, info) what to do, and returns those tool calls or that text, streamed or not,
so it works with event_stream_handler (NamedCallback) too. Whatever an agent driven by it
produces is MOCK: it shows the control flow, never what a real model would answer.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    RetryPromptPart,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel

MOCK_MODEL_PREFIX = "MOCK-"

Action = tuple  # ("tool", name, args) or ("text", content)
Policy = Callable[[list[ModelMessage], AgentInfo], list[Action]]


def tool(name: str, **args) -> Action:
    return ("tool", name, args)


def text(content: str) -> Action:
    return ("text", content)


def final(info: AgentInfo, value) -> Action:
    """Return a structured output through the agent's output tool."""
    out = info.output_tools[0]
    props = set((out.parameters_json_schema or {}).get("properties", {}))
    # Non-object outputs (list[str], ...) are wrapped in one "response" field by PydanticAI
    args = {"response": value} if props == {"response"} else value
    return ("tool", out.name, args)


def scripted_model(policy: Policy, name: str = "scripted") -> FunctionModel:
    def function(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        parts = []
        for kind, *rest in policy(messages, info):
            if kind == "tool":
                parts.append(ToolCallPart(tool_name=rest[0], args=rest[1]))
            else:
                parts.append(TextPart(content=rest[0]))
        return ModelResponse(parts=parts)

    async def stream_function(messages: list[ModelMessage], info: AgentInfo):
        for i, (kind, *rest) in enumerate(policy(messages, info)):
            if kind == "tool":
                yield {i: DeltaToolCall(name=rest[0], json_args=json.dumps(rest[1]),
                                        tool_call_id=f"mock_{uuid.uuid4().hex[:8]}")}
            else:
                yield rest[0]

    return FunctionModel(function, stream_function=stream_function, model_name=MOCK_MODEL_PREFIX + name)


# --- reading the conversation inside a policy -------------------------------------------------


def last_request_parts(messages: list[ModelMessage]) -> list:
    for m in reversed(messages):
        if isinstance(m, ModelRequest):
            return list(m.parts)
    return []


def _retried(part) -> bool:
    # PydanticAI 2.71 sends a tool's ModelRetry back as a ToolReturnPart with outcome "retried";
    # older versions used RetryPromptPart.
    return isinstance(part, RetryPromptPart) or (
        isinstance(part, ToolReturnPart) and getattr(part, "outcome", "success") == "retried")


def last_retry(messages: list[ModelMessage]):
    """The retry feedback in the last request, if the last tool call was refused."""
    return next((p for p in last_request_parts(messages) if _retried(p)), None)


def tool_returns(messages: list[ModelMessage], name: str) -> list:
    """Every successful return value of a tool so far, oldest first."""
    return [p.content for m in messages if isinstance(m, ModelRequest)
            for p in m.parts if isinstance(p, ToolReturnPart) and p.tool_name == name
            and getattr(p, "outcome", "success") == "success"]


def retries(messages: list[ModelMessage], name: str | None = None) -> list:
    """Every refused tool call so far (ModelRetry), optionally for one tool."""
    return [p for m in messages if isinstance(m, ModelRequest) for p in m.parts
            if _retried(p) and (name is None or getattr(p, "tool_name", None) == name)]


def requests_made(messages: list[ModelMessage]) -> int:
    return sum(isinstance(m, ModelResponse) for m in messages)
