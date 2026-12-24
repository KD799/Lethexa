from datetime import datetime, timedelta, timezone
from app.core.crypto import keyed_hash
import hmac
import logging
import re
import secrets
import threading
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Depends, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field

from app.schemas.auth import UserRegister
from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    get_current_user,
    require_admin,
    has_token_version_column,
)
from app.database import get_app_connection
from app.services.audit_logger import record_audit_event
from app.services.email_service import EmailDeliveryError, send_otp_email

logger = logging.getLogger(__name__)

_pending_signups: dict[str, dict] = {}
_signup_lock = threading.Lock()
OTP_TTL_MINUTES = 10
OTP_MAX_ATTEMPTS = 5


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class SignupStartRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    org_name: str = Field(min_length=2, max_length=200)
    domain: str = Field(default="", max_length=160)
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class SignupVerifyRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    code: str = Field(min_length=6, max_length=6)


def _hash_otp(email: str, code: str) -> str:
    return keyed_hash(f"{email.strip().lower()}:{code.strip()}", purpose="signup_otp")


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug[:64] or f"org-{str(uuid4())[:8]}"

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register_user(
    user_data: UserRegister,
    current_user=Depends(require_admin),
):
    hashed_password = hash_password(user_data.password)

    try:
        with get_app_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO users (email, password_hash, role)
                    VALUES (%s, %s, 'user')
                    ON CONFLICT DO NOTHING
                    RETURNING user_id::text, email, role
                    """,
                    (user_data.email, hashed_password),
                )

                user = cursor.fetchone()

                if not user:
                    raise HTTPException(
                        status_code=409,
                        detail="An account with this email already exists",
                    )

        return {
            "message": "Account created successfully",
            "user": user,
        }

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Unable to create account",
        )


@router.post("/login")
def login_user(
    form_data: OAuth2PasswordRequestForm = Depends(),
):
    email = form_data.username.strip().lower()

    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            supports_ver = has_token_version_column(cursor)
            if supports_ver:
                cursor.execute(
                    """
                    SELECT user_id::text, email, password_hash, role, is_active,
                           COALESCE(token_version, 1) AS token_version
                    FROM users
                    WHERE LOWER(email) = LOWER(%s)
                    """,
                    (email,),
                )
            else:
                cursor.execute(
                    """
                    SELECT user_id::text, email, password_hash, role, is_active,
                           1 AS token_version
                    FROM users
                    WHERE LOWER(email) = LOWER(%s)
                    """,
                    (email,),
                )
            user = cursor.fetchone()

    if (
        not user
        or not user["is_active"]
        or not verify_password(
            form_data.password,
            user["password_hash"],
        )
    ):
        raise HTTPException(
            status_code=401,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(
        user["user_id"],
        user["token_version"],
    )

    try:
        record_audit_event(
            request_id="AUTH",
            action="AUTH_LOGIN_SUCCESS",
            actor=user["email"],
            details={"role": user["role"]},
        )
    except Exception:
        pass

    return {
        "access_token": token,
        "token_type": "bearer",
    }


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user=Depends(get_current_user),
):
    if payload.current_password == payload.new_password:
        raise HTTPException(
            status_code=400,
            detail="New password must be different from current password",
        )

    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT password_hash FROM users WHERE user_id = %s::uuid",
                (current_user["user_id"],),
            )
            row = cursor.fetchone()
            if not row or not verify_password(payload.current_password, row["password_hash"]):
                raise HTTPException(status_code=400, detail="Current password is incorrect")

            new_hash = hash_password(payload.new_password)
            if has_token_version_column(cursor):
                cursor.execute(
                    """
                    UPDATE users
                    SET password_hash = %s,
                        token_version = COALESCE(token_version, 1) + 1
                    WHERE user_id = %s::uuid
                    RETURNING token_version
                    """,
                    (new_hash, current_user["user_id"]),
                )
                new_ver = cursor.fetchone()["token_version"]
            else:
                cursor.execute(
                    "UPDATE users SET password_hash = %s WHERE user_id = %s::uuid",
                    (new_hash, current_user["user_id"]),
                )
                new_ver = 1
            conn.commit()

    new_token = create_access_token(current_user["user_id"], new_ver)
    try:
        record_audit_event(
            request_id="AUTH",
            action="PASSWORD_CHANGED",
            actor=current_user["email"],
            details={"sessions_revoked": True},
        )
    except Exception:
        pass

    return {
        "message": "Password updated and previous sessions revoked",
        "access_token": new_token,
        "token_type": "bearer",
    }


@router.post("/logout")
def logout_user(current_user=Depends(get_current_user)):
    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            if has_token_version_column(cursor):
                cursor.execute(
                    """
                    UPDATE users
                    SET token_version = COALESCE(token_version, 1) + 1
                    WHERE user_id = %s::uuid
                    """,
                    (current_user["user_id"],),
                )
                conn.commit()
                try:
                    record_audit_event(
                        request_id="AUTH",
                        action="AUTH_LOGOUT",
                        actor=current_user["email"],
                        details={"token_revoked": True},
                    )
                except Exception:
                    pass
                return {"message": "Logged out and token revoked"}

    return {
        "message": (
            "Logged out (apply backend/migrations/005_token_version.sql "
            "as DB owner to enable server-side JWT revocation)"
        )
    }


@router.post("/signup/start")
def start_signup(payload: SignupStartRequest):
    email = payload.email.strip().lower()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        raise HTTPException(status_code=400, detail="Enter a valid email address")

    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SELECT 1 FROM users WHERE LOWER(email) = LOWER(%s) LIMIT 1", (email,))
            if cursor.fetchone():
                raise HTTPException(
                    status_code=409,
                    detail="An account with this email already exists",
                )

    otp = f"{secrets.randbelow(900000) + 100000}"
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=OTP_TTL_MINUTES)

    with _signup_lock:
        _pending_signups[email] = {
            "full_name": payload.full_name.strip(),
            "org_name": payload.org_name.strip(),
            "domain": payload.domain.strip(),
            "email": email,
            "password_hash": hash_password(payload.password),
            "otp_hash": _hash_otp(email, otp),
            "expires_at": expires_at,
            "attempts": 0,
        }

    email_delivered = True
    try:
        send_otp_email(email, otp)
    except EmailDeliveryError:
        email_delivered = False
        logger.warning("SMTP not configured/available; OTP generated for %s: %s", email, otp)

    return {
        "message": (
            "Verification OTP sent to your email address. Enter the 6-digit code to finish creating your account."
            if email_delivered
            else "OTP generated. SMTP is not configured locally — check the FastAPI backend console for your 6-digit OTP."
        ),
        "email": email,
        "email_delivered": email_delivered,
        "expires_in_minutes": OTP_TTL_MINUTES,
    }


@router.post("/signup/verify", status_code=status.HTTP_201_CREATED)
def verify_signup(payload: SignupVerifyRequest):
    email = payload.email.strip().lower()
    code = payload.code.strip()

    with _signup_lock:
        pending = _pending_signups.get(email)
        if not pending:
            raise HTTPException(
                status_code=400,
                detail="No pending signup found for this email. Please start account creation again.",
            )

        if datetime.now(timezone.utc) > pending["expires_at"]:
            _pending_signups.pop(email, None)
            raise HTTPException(
                status_code=400,
                detail="OTP expired. Please request a new verification code.",
            )

        if pending["attempts"] >= OTP_MAX_ATTEMPTS:
            _pending_signups.pop(email, None)
            raise HTTPException(
                status_code=429,
                detail="Too many incorrect OTP attempts. Please start signup again.",
            )

        pending["attempts"] += 1
        expected_hash = pending["otp_hash"]
        if not hmac.compare_digest(_hash_otp(email, code), expected_hash):
            remaining = max(0, OTP_MAX_ATTEMPTS - pending["attempts"])
            raise HTTPException(
                status_code=400,
                detail=f"Invalid OTP code. {remaining} attempt(s) remaining.",
            )

        signup_data = _pending_signups.pop(email)

    slug = f"{_slugify(signup_data['org_name'])}-{str(uuid4())[:6]}"
    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            supports_ver = has_token_version_column(cursor)
            if supports_ver:
                cursor.execute(
                    """
                    INSERT INTO users (email, password_hash, role, token_version)
                    VALUES (%s, %s, 'admin', 1)
                    ON CONFLICT DO NOTHING
                    RETURNING user_id::text, email, role
                    """,
                    (email, signup_data["password_hash"]),
                )
            else:
                cursor.execute(
                    """
                    INSERT INTO users (email, password_hash, role)
                    VALUES (%s, %s, 'admin')
                    ON CONFLICT DO NOTHING
                    RETURNING user_id::text, email, role
                    """,
                    (email, signup_data["password_hash"]),
                )
            user = cursor.fetchone()
            if not user:
                raise HTTPException(
                    status_code=409,
                    detail="An account with this email already exists",
                )

            cursor.execute(
                """
                SELECT
                    to_regclass('public.organizations') AS orgs,
                    to_regclass('public.org_memberships') AS mems,
                    to_regclass('public.subscriptions') AS subs
                """
            )
            tbls = cursor.fetchone()
            org = None
            if tbls and tbls.get("orgs") and tbls.get("mems") and tbls.get("subs"):
                cursor.execute(
                    """
                    INSERT INTO organizations
                        (name, slug, domain, region, privacy_contact, plan_code, subscription_status, credits_allocated)
                    VALUES (%s, %s, %s, 'India (ap-south-1)', %s, 'starter', 'trial', 1000)
                    RETURNING org_id::text, name, slug, plan_code
                    """,
                    (signup_data["org_name"], slug, signup_data["domain"], email),
                )
                org = cursor.fetchone()
                cursor.execute(
                    """
                    INSERT INTO org_memberships (org_id, user_id, role, invited_by)
                    VALUES (%s::uuid, %s::uuid, 'ADMIN', %s)
                    """,
                    (org["org_id"], user["user_id"], email),
                )
                cursor.execute(
                    """
                    INSERT INTO subscriptions (org_id, plan_code, billing_cycle, price_inr, status, payment_ref)
                    VALUES (%s::uuid, 'starter', 'monthly', 0, 'trial', %s)
                    """,
                    (org["org_id"], f"TRIAL-{str(uuid4())[:8].upper()}"),
                )
            conn.commit()

    try:
        record_audit_event(
            request_id=org["org_id"] if org else user["user_id"],
            action="ACCOUNT_SIGNUP_VERIFIED",
            actor=email,
            details={"org_name": signup_data["org_name"], "full_name": signup_data["full_name"]},
        )
    except Exception:
        pass

    return {
        "message": "Email verified and account created! You can now sign in.",
        "user": user,
        "organization": org,
    }


@router.get("/me")
def get_my_profile(current_user=Depends(get_current_user)):
    return {
        "user_id": current_user["user_id"],
        "email": current_user["email"],
        "role": current_user["role"],
        "org_id": current_user.get("org_id"),
        "org_name": current_user.get("org_name"),
        "plan_code": current_user.get("plan_code"),
        "org_role": current_user.get("org_role") or ("ADMIN" if current_user["role"] == "admin" else "VIEWER"),
    }