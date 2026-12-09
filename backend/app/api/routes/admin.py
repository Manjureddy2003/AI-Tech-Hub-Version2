from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field, field_validator

from backend.app.models.auth import AuthResponse, LoginRequest, UserResponse
from backend.app.models.referrals import ReferralReviewInput, ReferralListingStatusInput,AdminCompletionInput
from backend.app.services.admin_service import AdminService
from backend.app.services.auth_service import AuthService, AuthenticatedUser, get_auth_service, get_current_admin
from backend.app.services.payment_service import PaymentService, get_payment_service
from backend.app.services.referral_service import ReferralService, get_referral_service
from backend.app.services.referral_sample import SAMPLE_LINKED_ACCOUNT_ID, is_local_request

router = APIRouter(prefix="/admin", tags=["admin"])
protected = APIRouter(dependencies=[Depends(get_current_admin)])


class AccountStatusInput(BaseModel):
    blocked: bool
    reason: str = Field(min_length=5, max_length=1500)

    @field_validator("reason")
    @classmethod
    def valid_reason(cls, value):
        value = value.strip()
        if len(value) < 5:
            raise ValueError("Give a reason with at least 5 characters.")
        return value


def get_admin_service(auth: AuthService = Depends(get_auth_service), referrals: ReferralService = Depends(get_referral_service), payments: PaymentService = Depends(get_payment_service)):
    return AdminService(auth, referrals, payments)


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, auth: AuthService = Depends(get_auth_service)):
    token, user = auth.admin_login(payload.email, payload.password)
    return AuthResponse(access_token=token, user=user)


@protected.get("/me", response_model=UserResponse)
def me(admin: AuthenticatedUser = Depends(get_current_admin)):
    return UserResponse(id=admin.id, name=admin.name, email=admin.email)


@protected.post("/logout")
def logout(admin: AuthenticatedUser = Depends(get_current_admin), auth: AuthService = Depends(get_auth_service)):
    auth.admin_logout(admin)
    return {"message": "Admin sessions have been signed out."}


@protected.get("/overview")
def overview(request: Request, service: AdminService = Depends(get_admin_service)):
    return {**service.overview(), "sample_linked_account_id": SAMPLE_LINKED_ACCOUNT_ID
        if is_local_request(request) and service.referrals.sample_account_enabled else None}


@protected.get("/users")
def users(q: str = Query("", max_length=200), status: Literal["", "active", "blocked"] = "", limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0), service: AdminService = Depends(get_admin_service)):
    return service.users(q.strip(), status, limit, offset)


@protected.get("/users/{user_id}")
def user_detail(user_id: int, service: AdminService = Depends(get_admin_service)):
    return service.user_detail(user_id)


@protected.patch("/users/{user_id}/status")
def user_status(user_id: int, payload: AccountStatusInput, admin: AuthenticatedUser = Depends(get_current_admin), service: AdminService = Depends(get_admin_service)):
    return service.set_block(admin, user_id, payload.blocked, payload.reason)


@protected.get("/profiles")
def profiles(q: str = Query("", max_length=200), status: Literal["", "pending", "approved", "rejected"] = "", limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0), admin: AuthenticatedUser = Depends(get_current_admin), service: AdminService = Depends(get_admin_service)):
    return service.profiles(admin, q.strip(), status, limit, offset)


@protected.patch("/profiles/{user_id}")
def review(user_id: int, payload: ReferralReviewInput, request: Request, admin: AuthenticatedUser = Depends(get_current_admin), referrals: ReferralService = Depends(get_referral_service)):
    return referrals.review(admin, user_id, payload, local_request=is_local_request(request))


@protected.post('/profiles/{user_id}/payout/sync')
def payout_review_sync(user_id: int, admin: AuthenticatedUser = Depends(get_current_admin), referrals: ReferralService = Depends(get_referral_service)):
    return referrals.payout.review_sync(admin, user_id)


@protected.patch('/profiles/{user_id}/payout')
def payout_review(user_id: int, payload: ReferralReviewInput, admin: AuthenticatedUser = Depends(get_current_admin), referrals: ReferralService = Depends(get_referral_service)):
    return referrals.payout.review(admin, user_id, payload)


@protected.get("/records/{kind}")
def records(kind: Literal["listings", "requests", "payments", "withdrawals", "activity","completions"], q: str = Query("", max_length=200), status: str = Query("", max_length=50), limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0), service: AdminService = Depends(get_admin_service)):
    return service.records(kind, q.strip(), status, limit, offset)


@protected.patch("/listings/{listing_id}")
def listing_status(listing_id: int, payload: ReferralListingStatusInput, admin: AuthenticatedUser = Depends(get_current_admin), service: AdminService = Depends(get_admin_service)):
    return service.set_listing(admin, listing_id, payload.active)


@protected.post('/completions/{request_id}')
def completion_review(request_id:int,payload:AdminCompletionInput,request:Request,admin:AuthenticatedUser=Depends(get_current_admin),service:ReferralService=Depends(get_referral_service)):
    return service.completion.decide(admin,request_id,payload.decision,payload.note,admin=True,local_request=is_local_request(request))


@protected.post('/withdrawals/{withdrawal_id}/retry')
def withdrawal_review(withdrawal_id:str,admin:AuthenticatedUser=Depends(get_current_admin),service:ReferralService=Depends(get_referral_service)):
    return service.wallet.admin_retry(admin,withdrawal_id)


router.include_router(protected)
