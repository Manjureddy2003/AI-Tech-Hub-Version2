import json
from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request, Query
from pydantic import ValidationError
from typing import Literal

from backend.app.models.referrals import (
    ReferralListingInput, ReferralListingStatusInput, ReferralOrderInput,
    ReferralPaymentInput, ReferralProfileInput, ReferralReviewInput, ReferralStatusInput,
    ReferralEmployeeInput, ReferralWithdrawalInput,
    ReferralSamplePaymentInput,
    ReferralCompletionInput,SampleWithdrawalAction,
    ReferralPayoutInput,
)
from backend.app.services.auth_service import AuthenticatedUser, get_current_user, get_current_admin
from backend.app.services.referral_service import ReferralService, get_referral_service
from backend.app.services.referral_sample import is_local_request

router = APIRouter(prefix="/referrals", tags=["referrals"])


async def payout_payload(request: Request):
    # Default validation errors include original input. Strip it for banking data.
    raw = await request.body()
    if len(raw) > 16384:
        raise HTTPException(413, 'Payout details are too large.')
    try:
        return ReferralPayoutInput.model_validate(json.loads(raw))
    except ValidationError as exc:
        raise HTTPException(422, [{'loc': ['body', *error['loc']], 'msg': error['msg'], 'type': error['type']}
                                  for error in exc.errors(include_input=False, include_context=False)]) from None
    except (ValueError, UnicodeError):
        raise HTTPException(400, 'Enter valid payout details.') from None


@router.get('/payout-account')
def payout_account(user: AuthenticatedUser = Depends(get_current_user), service: ReferralService = Depends(get_referral_service)):
    return {'payout_account': service.payout.summary(user.id)}


@router.post('/payout-account', openapi_extra={'requestBody': {'required': True, 'content': {
    'application/json': {'schema': ReferralPayoutInput.model_json_schema()}}}})
def payout_submit(background_tasks: BackgroundTasks, payload: ReferralPayoutInput = Depends(payout_payload),
                  user: AuthenticatedUser = Depends(get_current_user), service: ReferralService = Depends(get_referral_service)):
    result = service.payout.submit(user, payload, process=False)
    background_tasks.add_task(service.payout.process, user)
    return result


@router.post('/payout-account/sync')
def payout_sync(user: AuthenticatedUser = Depends(get_current_user), service: ReferralService = Depends(get_referral_service)):
    return service.payout.process(user)


@router.get("/dashboard")
def dashboard(request: Request, user: AuthenticatedUser = Depends(get_current_user), service: ReferralService = Depends(get_referral_service)):
    return service.dashboard(user, local_request=is_local_request(request))


@router.put("/profile")
def profile(payload: ReferralProfileInput, user: AuthenticatedUser = Depends(get_current_user), service: ReferralService = Depends(get_referral_service)):
    return service.save_profile(user, payload)


@router.get("/listings")
def listings(request: Request, user: AuthenticatedUser = Depends(get_current_user), service: ReferralService = Depends(get_referral_service)):
    return {"listings": service.listings(local_request=is_local_request(request))}


@router.post("/employee-profile")
def employee_profile(payload: ReferralEmployeeInput, user: AuthenticatedUser = Depends(get_current_user), service: ReferralService = Depends(get_referral_service)):
    return service.submit_employee(user, payload)


@router.get("/wallet")
def wallet(user: AuthenticatedUser = Depends(get_current_user), service: ReferralService = Depends(get_referral_service)):
    return service.wallet.summary(user.id)


@router.post("/wallet/sync")
def wallet_sync(user: AuthenticatedUser = Depends(get_current_user), service: ReferralService = Depends(get_referral_service)):
    return service.wallet.refresh(user)


@router.post("/wallet/withdraw")
def withdraw(payload: ReferralWithdrawalInput, background_tasks:BackgroundTasks, user: AuthenticatedUser = Depends(get_current_user), service: ReferralService = Depends(get_referral_service)):
    result=service.wallet.withdraw(user,payload.expected_amount,process=False)
    background_tasks.add_task(service.wallet.process_withdrawal,user,result['withdrawal_id'])
    return result


@router.post("/wallet/withdrawals/{withdrawal_id}/retry")
def retry_withdrawal(withdrawal_id: str, payload: ReferralWithdrawalInput, background_tasks:BackgroundTasks, user: AuthenticatedUser = Depends(get_current_user), service: ReferralService = Depends(get_referral_service)):
    # Check ownership before queuing any provider work.
    with service._connect() as db:
        if not db.execute('SELECT 1 FROM referral_wallet_withdrawals WHERE id=? AND user_id=?',(withdrawal_id,user.id)).fetchone():
            from fastapi import HTTPException
            raise HTTPException(404,'Your withdrawal was not found.')
    background_tasks.add_task(service.wallet.process_withdrawal,user,withdrawal_id)
    return {'message':'Withdrawal status check queued.','wallet':service.wallet.summary(user.id)}


@router.get('/wallet/sample')
def sample_wallet(request:Request,user:AuthenticatedUser=Depends(get_current_user),service:ReferralService=Depends(get_referral_service)):
    service._require_sample_payment_access(is_local_request(request))
    return service.wallet.sample.summary(user.id)


@router.post('/wallet/sample/withdraw')
def sample_withdraw(payload:ReferralWithdrawalInput,request:Request,user:AuthenticatedUser=Depends(get_current_user),service:ReferralService=Depends(get_referral_service)):
    service._require_sample_payment_access(is_local_request(request))
    return service.wallet.sample.withdraw(user,payload.expected_amount)


@router.post('/wallet/sample/withdrawals/{withdrawal_id}')
def sample_advance(withdrawal_id:str,payload:SampleWithdrawalAction,request:Request,user:AuthenticatedUser=Depends(get_current_user),service:ReferralService=Depends(get_referral_service)):
    service._require_sample_payment_access(is_local_request(request))
    return service.wallet.sample.advance(user,withdrawal_id,payload.action)


@router.post('/requests/{request_id}/completion')
def completion(request_id:int,payload:ReferralCompletionInput,request:Request,user:AuthenticatedUser=Depends(get_current_user),service:ReferralService=Depends(get_referral_service)):
    return service.completion.decide(user,request_id,payload.decision,payload.note,local_request=is_local_request(request))


@router.post("/listings")
def create_listing(payload: ReferralListingInput, user: AuthenticatedUser = Depends(get_current_user), service: ReferralService = Depends(get_referral_service)):
    return service.create_listing(user, payload)


@router.patch("/listings/{listing_id}")
def listing_status(listing_id: int, payload: ReferralListingStatusInput, user: AuthenticatedUser = Depends(get_current_user), service: ReferralService = Depends(get_referral_service)):
    return service.set_listing_status(user, listing_id, payload.active)


@router.get("/admin/profiles")
def review_queue(user: AuthenticatedUser = Depends(get_current_admin), service: ReferralService = Depends(get_referral_service)):
    return {"profiles": service.review_queue(user)}


@router.patch("/admin/profiles/{user_id}")
def review(user_id: int, payload: ReferralReviewInput, request: Request, user: AuthenticatedUser = Depends(get_current_admin), service: ReferralService = Depends(get_referral_service)):
    return service.review(user, user_id, payload, local_request=is_local_request(request))


@router.post("/orders")
def order(payload: ReferralOrderInput, user: AuthenticatedUser = Depends(get_current_user), service: ReferralService = Depends(get_referral_service)):
    return service.create_order(user, payload.listing_id)


@router.post("/verify")
def verify(payload: ReferralPaymentInput, user: AuthenticatedUser = Depends(get_current_user), service: ReferralService = Depends(get_referral_service)):
    return service.verify_payment(user, payload)


@router.post("/sample-payments")
def sample_payment(payload: ReferralSamplePaymentInput, request: Request, user: AuthenticatedUser = Depends(get_current_user), service: ReferralService = Depends(get_referral_service)):
    return service.sample_payment(user, payload, local_request=is_local_request(request))


@router.post("/requests/{request_id}/sync")
def sync(request_id: int, request: Request, user: AuthenticatedUser = Depends(get_current_user), service: ReferralService = Depends(get_referral_service)):
    return service.sync_payment(user, request_id, local_request=is_local_request(request))


@router.get("/requests/{request_id}/contact")
def contact(request_id: int, request: Request, user: AuthenticatedUser = Depends(get_current_user), service: ReferralService = Depends(get_referral_service)):
    return service.contact(user, request_id, local_request=is_local_request(request))


@router.patch("/requests/{request_id}")
def status(request_id: int, payload: ReferralStatusInput, request: Request, user: AuthenticatedUser = Depends(get_current_user), service: ReferralService = Depends(get_referral_service)):
    return service.update_request(user, request_id, payload.status, payload.note, local_request=is_local_request(request),proof_url=str(payload.proof_url) if payload.proof_url else '')


@router.post("/webhook")
async def webhook(request: Request, x_razorpay_signature: str | None = Header(default=None), service: ReferralService = Depends(get_referral_service)):
    service.webhook(await request.body(), x_razorpay_signature)
    return {"ok": True}
