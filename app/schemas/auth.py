from typing import Any, Dict, Optional
from pydantic import BaseModel, Field, model_validator


class SendOtpRequest(BaseModel):
    phone: Optional[str] = None
    phoneOrEmail: Optional[str] = None

    @model_validator(mode="after")
    def validate_identifier(self):
        val = self.phone or self.phoneOrEmail
        if not val:
            raise ValueError("Either phone or phoneOrEmail is required")
        self.phone = val
        return self


class SendOtpResponse(BaseModel):
    success: bool = True
    message: str = "OTP sent successfully"


class VerifyOtpRequest(BaseModel):
    phone: Optional[str] = None
    phoneOrEmail: Optional[str] = None
    otp: str = Field(..., description="6-digit verification OTP")
    name: Optional[str] = None

    @model_validator(mode="after")
    def validate_identifier(self):
        val = self.phone or self.phoneOrEmail
        if not val:
            raise ValueError("Either phone or phoneOrEmail is required")
        self.phone = val
        return self


class LoginRequest(BaseModel):
    identifier: str
    password: str
    role: Optional[str] = None


class RegisterRequest(BaseModel):
    name: str
    email: Optional[str] = None
    loginId: Optional[str] = None
    password: str
    phone: Optional[str] = ""
    role: Optional[str] = "patient"


class ChangePasswordRequest(BaseModel):
    current_password: Optional[str] = Field(default=None, alias="currentPassword")
    new_password: str = Field(..., min_length=6, alias="newPassword")


class ForgotPasswordRequest(BaseModel):
    email: str


class TokenResponse(BaseModel):
    token: str
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    is_new_user: bool = False
    patient_id: str = ""
    uhid: str = ""
    user: Optional[Dict[str, Any]] = None


class RefreshTokenRequest(BaseModel):
    refresh_token: str
