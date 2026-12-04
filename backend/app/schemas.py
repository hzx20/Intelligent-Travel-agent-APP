"""API 请求/响应模型（pydantic，FastAPI 官方配套的数据校验库）。

对应关系：Node/Express 手写 req.body 校验 → pydantic 模型自动校验 + 自动生成接口文档
"""
from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator


MAX_PLAN_INPUT_BYTES = 256 * 1024
MAX_PLAN_MESSAGES = 200
MAX_PLAN_MESSAGE_CHARS = 4000
MAX_PLAN_USER_INPUT_CHARS = 500


class BoundedPlanInput(BaseModel):
    @model_validator(mode="after")
    def bound_payload(self):
        if len(self.model_dump_json().encode("utf-8")) > MAX_PLAN_INPUT_BYTES:
            raise ValueError("规划输入过大，请缩短对话后再试。")
        return self


class Message(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(max_length=MAX_PLAN_MESSAGE_CHARS)


class ClarifyRequest(BoundedPlanInput):
    history: list[Message] = Field(default_factory=list, max_length=MAX_PLAN_MESSAGES, description="对话历史")
    user_input: str = Field(min_length=1, max_length=MAX_PLAN_USER_INPUT_CHARS, description="用户本轮输入")
    prev_collected: dict = Field(default_factory=dict, description="之前已收集的需求字段")


class ClarifyResponse(BaseModel):
    collected: dict
    missing: list[str]
    question: Optional[str]
    done: bool


class ItineraryRequest(BoundedPlanInput):
    collected: dict = Field(..., description="M1 澄清完成后的需求字段")
