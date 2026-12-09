from __future__ import annotations

from pydantic import BaseModel, Field


class PaymentProduct(BaseModel):
    id: str
    name: str
    description: str
    price_paise: int
    currency: str = "INR"
    target_view: str


class PaymentCatalogResponse(BaseModel):
    products: list[PaymentProduct]


class CreatePaymentOrderRequest(BaseModel):
    item_ids: list[str] = Field(..., min_length=1, max_length=6)


class CreatePaymentOrderResponse(BaseModel):
    order_id: str
    key_id: str
    amount: int
    currency: str
    item_ids: list[str]
    item_names: list[str]


class VerifyPaymentRequest(BaseModel):
    razorpay_order_id: str | None = None
    razorpay_payment_id: str | None = None
    razorpay_signature: str | None = None


class PaymentRecord(BaseModel):
    order_id: str
    payment_id: str | None = None
    item_ids: list[str]
    item_names: list[str]
    amount: int
    currency: str
    status: str
    created_at: str
    paid_at: str | None = None


class VerifyPaymentResponse(BaseModel):
    message: str
    payment: PaymentRecord


class PaymentHistoryResponse(BaseModel):
    payments: list[PaymentRecord]


class PaymentAccessResponse(BaseModel):
    access: dict[str, bool]


class VoucherRequest(BaseModel):
    item_ids: list[str] = Field(..., min_length=1, max_length=6)
    voucher_code: str = Field(..., min_length=1, max_length=100)


class VoucherQuoteResponse(BaseModel):
    valid: bool
    subtotal: int
    discount: int
    amount: int
    currency: str = "INR"


class VoucherRedemptionResponse(BaseModel):
    message: str
    payment: PaymentRecord
