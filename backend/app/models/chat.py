from __future__ import annotations

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=2, max_length=8000)
    suppress_status_note: bool = Field(False, description='If true, do not append the default development status note to responses.')


class ChatResponse(BaseModel):
    answer: str
    used_ai: bool
    in_scope: bool


class PreviewChatRequest(BaseModel):
    document_name: str = Field(..., min_length=1, max_length=300)
    document_text: str = Field("", max_length=200000)
    question: str = Field(..., min_length=1, max_length=4000)


class PreviewChatResponse(BaseModel):
    answer: str
    used_ai: bool


class ConsultantMessage(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., min_length=1, max_length=4000)


class SolutionConsultantRequest(BaseModel):
    messages: list[ConsultantMessage] = Field(..., min_length=1, max_length=40)


class SolutionConsultantResponse(BaseModel):
    answer: str
    used_ai: bool


class ProductAgentChatRequest(BaseModel):
    product_name: str = Field(..., min_length=1, max_length=200)
    product_overview: str = Field(..., min_length=1, max_length=2000)
    product_features: str = Field(..., min_length=1, max_length=2000)
    product_pricing: str = Field(..., min_length=1, max_length=500)
    messages: list[ConsultantMessage] = Field(..., min_length=1, max_length=40)


class ProductAgentChatResponse(BaseModel):
    answer: str
    used_ai: bool


class ConsultantInquirySubmitRequest(BaseModel):
    messages: list[ConsultantMessage] = Field(..., min_length=1, max_length=40)
    contact_name: str = Field("", max_length=200)
    contact_email: str = Field("", max_length=300)
    contact_phone: str = Field("", max_length=50)


class ConsultantInquirySubmitResponse(BaseModel):
    success: bool
    message: str
    inquiry_id: str
