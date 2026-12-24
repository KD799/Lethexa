from datetime import datetime, timedelta, timezone
import re
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    has_token_version_column,
    require_admin,
)
from app.database import get_app_connection
from app.services.audit_logger import record_audit_event

router = APIRouter(prefix="/organizations", tags=["Organizations, Subscriptions & RBAC"])

VALID_ROLES = {"ADMIN", "REVIEWER", "OPERATOR", "VIEWER"}

PLANS = {
    "starter": {
        "plan_code": "starter",
        "name": "Starter",
        "price_monthly_inr": 0,
        "price_annual_inr": 0,
        "credits": 1000,
        "max_connectors": 2,
        "rag_canary_probes": False,
        "features": [
            "Up to 2 PostgreSQL / S3 connectors",
            "1,000 PII discovery credits / month",
            "Dry-run preview & SHA-256 audit chain",
            "PDF evidence reports",
        ],
    },
    "growth": {
        "plan_code": "growth",
        "name": "Growth",
        "price_monthly_inr": 19999,
        "price_annual_inr": 199990,
        "credits": 15000,
        "max_connectors": 10,
        "rag_canary_probes": True,
        "features": [
            "Up to 10 connectors including pgvector",
            "15,000 PII discovery credits / month",
            "Four-Eyes RBAC & Mask Mode (GST/RBI)",
            "Verifiable AI/RAG canary probes",
            "Consent Manager webhook ingestion",
        ],
    },
    "enterprise": {
        "plan_code": "enterprise",
        "name": "Enterprise VPC",
        "price_monthly_inr": 79999,
        "price_annual_inr": 799990,
        "credits": 100000,
        "max_connectors": 999,
        "rag_canary_probes": True,
        "features": [
            "Unlimited VPC connectors (zero data egress)",
            "100,000 PII discovery credits / month",
            "S3 Object Lock WORM audit anchoring",
            "Dedicated 72h DPBI breach scoping",
            "Priority engineering SLA",
        ],
    },
}

ROLE_PERMISSIONS = {
    "ADMIN": ["manage_org", "manage_billing", "manage_rbac", "run_scan", "create_dsr", "verify_dsr", "approve_dsr", "view_reports"],
    "REVIEWER": ["run_scan", "verify_dsr", "approve_dsr", "view_reports"],
    "OPERATOR": ["run_scan", "create_dsr", "verify_dsr", "view_reports"],
    "VIEWER": ["view_reports"],
}


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug[:64] or f"org-{str(uuid4())[:8]}"


def _tables_ready(cursor) -> bool:
    cursor.execute(
        """
        SELECT
            to_regclass('public.organizations') AS orgs,
            to_regclass('public.subscriptions') AS subs,
            to_regclass('public.org_memberships') AS mems
        """
    )
    row = cursor.fetchone()
    if not row:
        return False
    return bool(row["orgs"] and row["subs"] and row["mems"])


def _require_tables(cursor):
    if not _tables_ready(cursor):
        raise HTTPException(
            status_code=503,
            detail=(
                "Organization tables are not initialized. Run "
                "backend/migrations/006_orgs_subscriptions_rbac.sql as PostgreSQL owner."
            ),
        )


class OrgOnboardRequest(BaseModel):
    org_name: str = Field(min_length=2, max_length=200)
    domain: str = Field(default="", max_length=160)
    region: str = Field(default="India (ap-south-1)", max_length=64)
    privacy_contact: str = Field(default="", max_length=255)
    admin_email: str = Field(min_length=5, max_length=255)
    admin_password: str = Field(min_length=8, max_length=128)


class SubscribeRequest(BaseModel):
    plan_code: str = Field(min_length=2, max_length=32)
    billing_cycle: str = Field(default="monthly", pattern="^(monthly|annual)$")


class MemberInviteRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    role: str = Field(default="OPERATOR")


class RoleUpdateRequest(BaseModel):
    role: str


class MemberStatusRequest(BaseModel):
    is_active: bool


@router.get("/plans")
def list_plans():
    return {
        "plans": list(PLANS.values()),
        "role_permissions": ROLE_PERMISSIONS,
    }


@router.post("/onboard", status_code=status.HTTP_201_CREATED)
def onboard_organization(payload: OrgOnboardRequest):
    admin_email = payload.admin_email.strip().lower()
    slug = f"{_slugify(payload.org_name)}-{str(uuid4())[:6]}"
    password_hash = hash_password(payload.admin_password)

    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            _require_tables(cursor)
            supports_ver = has_token_version_column(cursor)

            cursor.execute(
                """
                INSERT INTO organizations
                    (name, slug, domain, region, privacy_contact, plan_code, subscription_status, credits_allocated)
                VALUES (%s, %s, %s, %s, %s, 'starter', 'trial', %s)
                RETURNING org_id::text, name, slug, domain, region, plan_code, subscription_status, credits_allocated, credits_used
                """,
                (
                    payload.org_name.strip(),
                    slug,
                    payload.domain.strip(),
                    payload.region.strip(),
                    payload.privacy_contact.strip() or admin_email,
                    PLANS["starter"]["credits"],
                ),
            )
            org = cursor.fetchone()

            if supports_ver:
                cursor.execute(
                    """
                    INSERT INTO users (email, password_hash, role, token_version)
                    VALUES (%s, %s, 'admin', 1)
                    RETURNING user_id::text, email, role, token_version
                    """,
                    (admin_email, password_hash),
                )
            else:
                cursor.execute(
                    """
                    INSERT INTO users (email, password_hash, role)
                    VALUES (%s, %s, 'admin')
                    RETURNING user_id::text, email, role, 1 AS token_version
                    """,
                    (admin_email, password_hash),
                )
            admin_user = cursor.fetchone()

            cursor.execute(
                """
                INSERT INTO org_memberships (org_id, user_id, role, invited_by)
                VALUES (%s::uuid, %s::uuid, 'ADMIN', %s)
                """,
                (org["org_id"], admin_user["user_id"], admin_email),
            )

            cursor.execute(
                """
                INSERT INTO subscriptions (org_id, plan_code, billing_cycle, price_inr, status, payment_ref)
                VALUES (%s::uuid, 'starter', 'monthly', 0, 'trial', %s)
                RETURNING subscription_id::text, plan_code, billing_cycle, price_inr, status, payment_ref, renews_at
                """,
                (org["org_id"], f"TRIAL-{str(uuid4())[:8].upper()}"),
            )
            subscription = cursor.fetchone()
            conn.commit()

    token = create_access_token(admin_user["user_id"], admin_user["token_version"])
    try:
        record_audit_event(
            request_id=org["org_id"],
            action="ORGANIZATION_ONBOARDED",
            actor=admin_email,
            details={"org_name": org["name"], "plan_code": "starter"},
        )
    except Exception:
        pass

    return {
        "message": "Organization and admin account created",
        "organization": org,
        "admin": {"user_id": admin_user["user_id"], "email": admin_user["email"], "role": "ADMIN"},
        "subscription": subscription,
        "access_token": token,
        "token_type": "bearer",
    }


@router.get("/me")
def get_my_organization(current_user=Depends(get_current_user)):
    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            _require_tables(cursor)
            cursor.execute(
                """
                SELECT o.org_id::text, o.name, o.slug, o.domain, o.region, o.privacy_contact,
                       o.plan_code, o.subscription_status, o.credits_allocated, o.credits_used,
                       m.role AS my_role
                FROM org_memberships m
                JOIN organizations o ON o.org_id = m.org_id
                WHERE m.user_id = %s::uuid
                LIMIT 1
                """,
                (current_user["user_id"],),
            )
            org = cursor.fetchone()
            if not org:
                return {"organization": None, "subscription": None, "members": [], "role_permissions": ROLE_PERMISSIONS}

            cursor.execute(
                """
                SELECT subscription_id::text, plan_code, billing_cycle, price_inr, status, payment_ref, started_at, renews_at
                FROM subscriptions
                WHERE org_id = %s::uuid
                ORDER BY started_at DESC
                LIMIT 1
                """,
                (org["org_id"],),
            )
            subscription = cursor.fetchone()

            cursor.execute(
                """
                SELECT u.user_id::text, u.email, u.is_active, m.role, m.invited_by, m.created_at
                FROM org_memberships m
                JOIN users u ON u.user_id = m.user_id
                WHERE m.org_id = %s::uuid
                ORDER BY m.created_at ASC
                """,
                (org["org_id"],),
            )
            members = cursor.fetchall()

    return {
        "organization": org,
        "subscription": subscription,
        "members": members,
        "role_permissions": ROLE_PERMISSIONS,
    }


@router.post("/subscribe")
def subscribe_plan(payload: SubscribeRequest, current_user=Depends(require_admin)):
    plan_key = payload.plan_code.strip().lower()
    if plan_key not in PLANS:
        raise HTTPException(status_code=400, detail=f"Unknown plan: {payload.plan_code}")
    plan = PLANS[plan_key]
    price = plan["price_annual_inr"] if payload.billing_cycle == "annual" else plan["price_monthly_inr"]
    days = 365 if payload.billing_cycle == "annual" else 30
    renews_at = datetime.now(timezone.utc) + timedelta(days=days)
    payment_ref = f"LTX-{uuid4().hex[:10].upper()}"

    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            _require_tables(cursor)
            cursor.execute(
                "SELECT org_id::text FROM org_memberships WHERE user_id = %s::uuid LIMIT 1",
                (current_user["user_id"],),
            )
            row = cursor.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="No organization found for this admin account")
            org_id = row["org_id"]

            cursor.execute(
                """
                UPDATE organizations
                SET plan_code = %s, subscription_status = 'active', credits_allocated = %s
                WHERE org_id = %s::uuid
                RETURNING org_id::text, name, plan_code, subscription_status, credits_allocated, credits_used
                """,
                (plan_key, plan["credits"], org_id),
            )
            org = cursor.fetchone()

            cursor.execute(
                """
                INSERT INTO subscriptions (org_id, plan_code, billing_cycle, price_inr, status, payment_ref, renews_at)
                VALUES (%s::uuid, %s, %s, %s, 'active', %s, %s)
                RETURNING subscription_id::text, plan_code, billing_cycle, price_inr, status, payment_ref, renews_at
                """,
                (org_id, plan_key, payload.billing_cycle, price, payment_ref, renews_at),
            )
            sub = cursor.fetchone()
            conn.commit()

    try:
        record_audit_event(
            request_id=org_id,
            action="SUBSCRIPTION_UPDATED",
            actor=current_user["email"],
            details={"plan_code": plan_key, "billing_cycle": payload.billing_cycle, "price_inr": price, "payment_ref": payment_ref},
        )
    except Exception:
        pass

    return {"message": f"Subscribed to {plan['name']}", "organization": org, "subscription": sub}


@router.post("/members", status_code=status.HTTP_201_CREATED)
def add_member(payload: MemberInviteRequest, current_user=Depends(require_admin)):
    role = payload.role.strip().upper()
    if role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail=f"Invalid role. Must be one of {sorted(VALID_ROLES)}")

    email = payload.email.strip().lower()
    pw_hash = hash_password(payload.password)
    app_role = "admin" if role == "ADMIN" else "user"

    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            _require_tables(cursor)
            cursor.execute(
                "SELECT org_id::text FROM org_memberships WHERE user_id = %s::uuid LIMIT 1",
                (current_user["user_id"],),
            )
            org_row = cursor.fetchone()
            if not org_row:
                raise HTTPException(status_code=404, detail="No organization found for this admin account")
            org_id = org_row["org_id"]

            cursor.execute("SELECT user_id::text FROM users WHERE LOWER(email) = LOWER(%s)", (email,))
            existing = cursor.fetchone()
            existed_already = bool(existing)
            if existing:
                member_user_id = existing["user_id"]
            else:
                if has_token_version_column(cursor):
                    cursor.execute(
                        "INSERT INTO users (email, password_hash, role, token_version) VALUES (%s, %s, %s, 1) RETURNING user_id::text",
                        (email, pw_hash, app_role),
                    )
                else:
                    cursor.execute(
                        "INSERT INTO users (email, password_hash, role) VALUES (%s, %s, %s) RETURNING user_id::text",
                        (email, pw_hash, app_role),
                    )
                member_user_id = cursor.fetchone()["user_id"]

            cursor.execute(
                """
                INSERT INTO org_memberships (org_id, user_id, role, invited_by)
                VALUES (%s::uuid, %s::uuid, %s, %s)
                ON CONFLICT (org_id, user_id) DO UPDATE SET role = EXCLUDED.role
                RETURNING membership_id::text, user_id::text, role, invited_by
                """,
                (org_id, member_user_id, role, current_user["email"]),
            )
            membership = cursor.fetchone()
            conn.commit()

    try:
        record_audit_event(
            request_id=org_id,
            action="RBAC_MEMBER_ADDED",
            actor=current_user["email"],
            details={"member_email": email, "role": role, "existed_already": existed_already},
        )
    except Exception:
        pass

    msg = (
        f"Existing Lethexa user added with role {role}. "
        "They must sign in using their existing password (temporary password was not applied)."
        if existed_already
        else f"Member added with role {role}"
    )
    return {"message": msg, "member": {**membership, "email": email}}


@router.patch("/members/{user_id}/role")
def update_member_role(user_id: str, payload: RoleUpdateRequest, current_user=Depends(require_admin)):
    role = payload.role.strip().upper()
    if role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail=f"Invalid role. Must be one of {sorted(VALID_ROLES)}")

    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            _require_tables(cursor)
            cursor.execute(
                "SELECT org_id::text FROM org_memberships WHERE user_id = %s::uuid LIMIT 1",
                (current_user["user_id"],),
            )
            org_row = cursor.fetchone()
            if not org_row:
                raise HTTPException(status_code=404, detail="No organization found")
            org_id = org_row["org_id"]

            cursor.execute(
                """
                UPDATE org_memberships
                SET role = %s
                WHERE org_id = %s::uuid AND user_id = %s::uuid
                RETURNING user_id::text, role
                """,
                (role, org_id, user_id),
            )
            updated = cursor.fetchone()
            if not updated:
                raise HTTPException(status_code=404, detail="Member not found in organization")

            cursor.execute(
                "UPDATE users SET role = %s WHERE user_id = %s::uuid",
                ("admin" if role == "ADMIN" else "user", user_id),
            )
            conn.commit()

    try:
        record_audit_event(
            request_id=org_id,
            action="RBAC_ROLE_UPDATED",
            actor=current_user["email"],
            details={"target_user_id": user_id, "new_role": role},
        )
    except Exception:
        pass

    return {"message": "Member role updated", "member": updated}


@router.patch("/members/{user_id}/status")
def update_member_status(user_id: str, payload: MemberStatusRequest, current_user=Depends(require_admin)):
    if user_id == current_user["user_id"] and not payload.is_active:
        raise HTTPException(status_code=400, detail="Administrators cannot suspend themselves")

    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            _require_tables(cursor)
            cursor.execute(
                "SELECT org_id::text FROM org_memberships WHERE user_id = %s::uuid LIMIT 1",
                (current_user["user_id"],),
            )
            org_row = cursor.fetchone()
            if not org_row:
                raise HTTPException(status_code=404, detail="No organization found")
            org_id = org_row["org_id"]

            cursor.execute(
                "SELECT 1 FROM org_memberships WHERE org_id = %s::uuid AND user_id = %s::uuid",
                (org_id, user_id),
            )
            if not cursor.fetchone():
                raise HTTPException(status_code=404, detail="Member not found in organization")

            if has_token_version_column(cursor) and not payload.is_active:
                cursor.execute(
                    """
                    UPDATE users
                    SET is_active = %s,
                        token_version = COALESCE(token_version, 1) + 1
                    WHERE user_id = %s::uuid
                    RETURNING user_id::text, email, is_active
                    """,
                    (payload.is_active, user_id),
                )
            else:
                cursor.execute(
                    """
                    UPDATE users
                    SET is_active = %s
                    WHERE user_id = %s::uuid
                    RETURNING user_id::text, email, is_active
                    """,
                    (payload.is_active, user_id),
                )
            updated = cursor.fetchone()
            conn.commit()

    try:
        record_audit_event(
            request_id=org_id,
            action="MEMBER_STATUS_CHANGED",
            actor=current_user["email"],
            details={"target_user_id": user_id, "is_active": payload.is_active},
        )
    except Exception:
        pass

    return {
        "message": "Member reactivated" if payload.is_active else "Member suspended and tokens revoked",
        "member": updated,
    }


@router.delete("/members/{user_id}")
def remove_member(user_id: str, current_user=Depends(require_admin)):
    if user_id == current_user["user_id"]:
        raise HTTPException(status_code=400, detail="Administrators cannot remove themselves")

    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            _require_tables(cursor)
            cursor.execute(
                "SELECT org_id::text FROM org_memberships WHERE user_id = %s::uuid LIMIT 1",
                (current_user["user_id"],),
            )
            org_row = cursor.fetchone()
            if not org_row:
                raise HTTPException(status_code=404, detail="No organization found")
            org_id = org_row["org_id"]

            cursor.execute(
                "DELETE FROM org_memberships WHERE org_id = %s::uuid AND user_id = %s::uuid RETURNING user_id::text",
                (org_id, user_id),
            )
            deleted = cursor.fetchone()
            if not deleted:
                raise HTTPException(status_code=404, detail="Member not found in organization")
            conn.commit()

    return {"message": "Member removed", "user_id": user_id}
