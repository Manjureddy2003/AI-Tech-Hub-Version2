from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, SecretStr, field_validator, model_validator


class ReferralInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class ReferralProfileInput(ReferralInput):
    role: Literal["applicant", "employee", "both"]
    experience: Literal["fresher", "experienced"]
    contact_email: str = Field(min_length=5, max_length=200)
    contact_phone: str = Field(default="", max_length=24, pattern=r"^(\+?[0-9][0-9 ()-]{7,23})?$")
    profile_url: HttpUrl
    company: str = Field(default="", max_length=120)
    company_email: str = Field(default="", max_length=200)
    evidence_url: HttpUrl
    verification_note: str = Field(min_length=10, max_length=1500)
    consent: Literal[True]

    @field_validator("contact_email", "company_email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        import re
        value = value.strip().lower()
        if value and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            raise ValueError("Enter a valid email address.")
        return value

    @field_validator("contact_phone")
    @classmethod
    def phone_number(cls, value):
        import re
        if not value:
            return ""
        digits = re.sub(r"\D", "", value)
        if not 8 <= len(digits) <= 15:
            raise ValueError("Enter a phone number with 8 to 15 digits, including country code.")
        return ("+" if value.startswith("+") else "") + digits

    @model_validator(mode="after")
    def employee_details(self):
        if self.role in {"employee", "both"} and (not self.company.strip() or not self.company_email):
            raise ValueError("Employees must provide their company and work email.")
        return self


class ReferralListingInput(ReferralInput):
    title: str = Field(min_length=3, max_length=160)
    job_id: str = Field(min_length=1, max_length=100)
    location: str = Field(min_length=2, max_length=160)
    eligibility: Literal["fresher", "experienced", "both"]
    job_url: HttpUrl
    description: str = Field(min_length=20, max_length=5000)


class ReferralReviewInput(ReferralInput):
    status: Literal["approved", "rejected"]
    note: str = Field(min_length=5, max_length=1500)
    linked_account_id: str = Field(default="", max_length=80, pattern=r"^(acc_[A-Za-z0-9]+)?$")
    payout_last4: str = Field(default="", pattern=r"^(\d{4})?$")


class ReferralOrderInput(ReferralInput):
    listing_id: int = Field(gt=0)


class ReferralSamplePaymentInput(ReferralOrderInput):
    consent: Literal[True]


class ReferralPaymentInput(ReferralInput):
    razorpay_order_id: str = Field(min_length=6, max_length=100, pattern=r"^order_[A-Za-z0-9]+$")
    razorpay_payment_id: str = Field(min_length=4, max_length=100, pattern=r"^pay_[A-Za-z0-9]+$")
    razorpay_signature: str = Field(pattern=r"^[a-f0-9]{64}$")


class ReferralStatusInput(ReferralInput):
    status: Literal["contacted", "referred"]
    note: str = Field(default="", max_length=1500)
    proof_url: HttpUrl | None = None


class ReferralCompletionInput(ReferralInput):
    decision: Literal['confirm','dispute']
    note: str = Field(min_length=5,max_length=1500)


class AdminCompletionInput(ReferralInput):
    decision: Literal['confirm','reject']
    note: str = Field(min_length=5,max_length=1500)


class SampleWithdrawalAction(ReferralInput):
    action: Literal['release','settle','fail','retry']


class ReferralListingStatusInput(ReferralInput):
    active: bool


class ReferralEmployeeInput(ReferralInput):
    company: str = Field(min_length=2, max_length=120)
    company_email: str = Field(min_length=5, max_length=200)
    evidence_url: HttpUrl
    verification_note: str = Field(min_length=10, max_length=1500)
    consent: Literal[True]

    @field_validator("company_email")
    @classmethod
    def work_email(cls, value):
        import re
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            raise ValueError("Enter a valid work email.")
        return value.lower()


class ReferralWithdrawalInput(ReferralInput):
    consent: Literal[True]
    expected_amount: int | None = Field(default=None,gt=0)


class ReferralPayoutInput(ReferralInput):
    account_holder_name: str = Field(min_length=4, max_length=200)
    phone: str = Field(pattern=r'^\+91[6-9][0-9]{9}$')
    account_number: SecretStr
    account_number_confirmation: SecretStr
    ifsc: str = Field(pattern=r'^[A-Z]{4}0[A-Z0-9]{6}$')
    pan: SecretStr
    consent: Literal[True]

    @field_validator('account_number', 'account_number_confirmation')
    @classmethod
    def bank_number(cls, value):
        import re
        if not re.fullmatch(r'[0-9]{6,20}', value.get_secret_value().strip()):
            raise ValueError('Enter a bank account number with 6 to 20 digits.')
        return SecretStr(value.get_secret_value().strip())

    @field_validator('pan')
    @classmethod
    def personal_pan(cls, value):
        import re
        normalized=value.get_secret_value().strip().upper()
        if not re.fullmatch(r'[A-Z]{3}P[A-Z][0-9]{4}[A-Z]', normalized):
            raise ValueError('Enter a valid individual PAN for the account holder.')
        return SecretStr(normalized)

    @model_validator(mode='after')
    def matching_bank_number(self):
        if self.account_number.get_secret_value()!=self.account_number_confirmation.get_secret_value():
            raise ValueError('Bank account numbers must match.')
        return self
