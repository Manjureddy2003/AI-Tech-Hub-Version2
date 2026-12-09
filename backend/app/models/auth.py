from __future__ import annotations

from pydantic import BaseModel, Field


class SignupRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=200)
    password: str = Field(..., min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=200)
    password: str = Field(..., min_length=8, max_length=128)


class GoogleLoginRequest(BaseModel):
    credential: str = Field(..., min_length=20, max_length=10000)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=200)


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=20, max_length=500)
    new_password: str = Field(..., min_length=8, max_length=128)


class AuthMessageResponse(BaseModel):
    message: str


class UserResponse(BaseModel):
    id: int
    name: str
    email: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse
