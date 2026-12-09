from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Request

from backend.app.models.payments import (
    CreatePaymentOrderRequest,
    CreatePaymentOrderResponse,
    PaymentCatalogResponse,
    PaymentAccessResponse,
    PaymentHistoryResponse,
    VerifyPaymentRequest,
    VerifyPaymentResponse,
    VoucherQuoteResponse,
    VoucherRedemptionResponse,
    VoucherRequest,
)
from backend.app.services.auth_service import AuthenticatedUser, get_current_user
from backend.app.services.payment_service import PaymentService, get_payment_service


router = APIRouter(prefix="/payments", tags=["payments"])


@router.get("/catalog", response_model=PaymentCatalogResponse)
def payment_catalog(
    _: AuthenticatedUser = Depends(get_current_user),
    service: PaymentService = Depends(get_payment_service),
) -> PaymentCatalogResponse:
    return PaymentCatalogResponse(products=service.catalog())


@router.post("/orders", response_model=CreatePaymentOrderResponse)
def create_payment_order(
    payload: CreatePaymentOrderRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    service: PaymentService = Depends(get_payment_service),
) -> CreatePaymentOrderResponse:
    try:
        order = service.create_order(user, payload.item_ids)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return CreatePaymentOrderResponse(**order)


@router.post("/verify", response_model=VerifyPaymentResponse)
def verify_payment(
    payload: VerifyPaymentRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    service: PaymentService = Depends(get_payment_service),
) -> VerifyPaymentResponse:
    if not payload.razorpay_order_id or not payload.razorpay_payment_id or not payload.razorpay_signature:
        raise HTTPException(
            status_code=400,
            detail="razorpay_order_id, razorpay_payment_id, and razorpay_signature are required.",
        )
    payment = service.verify_payment(
        user,
        payload.razorpay_order_id,
        payload.razorpay_payment_id,
        payload.razorpay_signature,
    )
    return VerifyPaymentResponse(message="Payment verified successfully.", payment=payment)


@router.get("/history", response_model=PaymentHistoryResponse)
def payment_history(
    user: AuthenticatedUser = Depends(get_current_user),
    service: PaymentService = Depends(get_payment_service),
) -> PaymentHistoryResponse:
    return PaymentHistoryResponse(payments=service.history(user.id))


@router.get("/access", response_model=PaymentAccessResponse)
def payment_access(
    user: AuthenticatedUser = Depends(get_current_user),
    service: PaymentService = Depends(get_payment_service),
) -> PaymentAccessResponse:
    return PaymentAccessResponse(access=service.access(user.id))


@router.post("/voucher/validate", response_model=VoucherQuoteResponse)
def validate_voucher(
    payload: VoucherRequest,
    _: AuthenticatedUser = Depends(get_current_user),
    service: PaymentService = Depends(get_payment_service),
) -> VoucherQuoteResponse:
    try:
        quote = service.voucher_quote(payload.item_ids, payload.voucher_code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return VoucherQuoteResponse(**quote)


@router.post("/voucher/redeem", response_model=VoucherRedemptionResponse)
def redeem_voucher(
    payload: VoucherRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    service: PaymentService = Depends(get_payment_service),
) -> VoucherRedemptionResponse:
    try:
        payment = service.redeem_voucher(user, payload.item_ids, payload.voucher_code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return VoucherRedemptionResponse(
        message="Voucher applied. Your selected tools are now unlocked.",
        payment=payment,
    )


@router.post("/webhook")
async def payment_webhook(
    request: Request,
    x_razorpay_signature: str | None = Header(default=None),
    service: PaymentService = Depends(get_payment_service),
) -> dict[str, bool]:
    service.process_webhook(await request.body(), x_razorpay_signature)
    return {"ok": True}
