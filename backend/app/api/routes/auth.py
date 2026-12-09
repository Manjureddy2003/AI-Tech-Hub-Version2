from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.app.models.auth import (
    AuthMessageResponse,
    AuthResponse,
    ForgotPasswordRequest,
    GoogleLoginRequest,
    LoginRequest,
    ResetPasswordRequest,
    SignupRequest,
    UserResponse,
)
from backend.app.services.auth_service import AuthService, get_auth_service, get_current_user, AuthenticatedUser

router = APIRouter(tags=["auth"])


@router.post("/auth/signup", response_model=AuthResponse)
def signup(payload: SignupRequest, auth_service: AuthService = Depends(get_auth_service)) -> AuthResponse:
    access_token, user = auth_service.signup(payload.name, payload.email, payload.password)
    auth_service.record_activity(user.id, "signup", "POST", "/auth/signup")
    return AuthResponse(access_token=access_token, user=user)


@router.post("/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, auth_service: AuthService = Depends(get_auth_service)) -> AuthResponse:
    access_token, user = auth_service.login(payload.email, payload.password)
    auth_service.record_activity(user.id, "login", "POST", "/auth/login")
    return AuthResponse(access_token=access_token, user=user)


@router.post("/auth/google", response_model=AuthResponse)
def google_login(payload: GoogleLoginRequest, auth_service: AuthService = Depends(get_auth_service)) -> AuthResponse:
    access_token, user = auth_service.login_with_google(payload.credential)
    auth_service.record_activity(user.id, "google_login", "POST", "/auth/google")
    return AuthResponse(access_token=access_token, user=user)


@router.post("/auth/forgot-password", response_model=AuthMessageResponse)
def forgot_password(
    payload: ForgotPasswordRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthMessageResponse:
    auth_service.request_password_reset(payload.email)
    return AuthMessageResponse(message="If an account exists for that email, a password reset link has been sent.")


@router.post("/auth/reset-password", response_model=AuthMessageResponse)
def reset_password(
    payload: ResetPasswordRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthMessageResponse:
    auth_service.reset_password(payload.token, payload.new_password)
    return AuthMessageResponse(message="Your password has been reset. You can now log in with the new password.")


@router.get("/auth/me", response_model=UserResponse)
def current_user(user: AuthenticatedUser = Depends(get_current_user)) -> UserResponse:
    return UserResponse(id=user.id, name=user.name, email=user.email)
