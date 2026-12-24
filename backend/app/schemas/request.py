
from pydantic import BaseModel, Field, field_validator
from typing import Literal
import re


class RequestCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=5, max_length=254)

    request_type: Literal["access", "deletion"]
    jurisdiction: Literal["GDPR", "DPDP"] = "GDPR"

    @field_validator("full_name")
    @classmethod
    def validate_name(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("Name cannot be empty")

        return value

    @field_validator("email")
    @classmethod
    def validate_email_or_phone(cls, value):
        value = value.strip()
        lower = value.lower()

        email_pattern = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
        digits = re.sub(r"[\s\-()]+", "", value)
        phone_pattern = r"^\+?[0-9]{10,15}$"

        if re.match(email_pattern, lower):
            return lower
        if re.match(phone_pattern, digits):
            return digits

        raise ValueError("Enter a valid email address or phone number (10-15 digits)")


class RequestResponse(BaseModel):
    request_id: str
    full_name: str
    email: str
    request_type: str
    status: str
    created_at: str
