from datetime import datetime, timedelta, timezone

from jose import jwt, JWTError
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pwdlib import PasswordHash

from app.core.config import (
    JWT_SECRET,
    JWT_ALGORITHM,
    ACCESS_TOKEN_EXPIRE_MINUTES,
)
from app.database import get_app_connection

password_hash = PasswordHash.recommended()

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/auth/login"
)


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return password_hash.verify(password, hashed)


def create_access_token(user_id: str, token_version: int = 1) -> str:
    expires = datetime.now(timezone.utc) + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": user_id,
        "ver": token_version,
        "exp": expires,
    }

    return jwt.encode(
        payload,
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )


def has_token_version_column(cursor) -> bool:
    cursor.execute(
        """
        SELECT 1
        FROM information_schema.columns
        WHERE table_name = 'users' AND column_name = 'token_version'
        LIMIT 1
        """
    )
    return cursor.fetchone() is not None


def _attach_org_context(cursor, user: dict) -> dict:
    """Attach org_id, org_name, plan_code, and org_role from org_memberships if present."""
    enriched = dict(user)
    enriched.setdefault("org_id", None)
    enriched.setdefault("org_name", None)
    enriched.setdefault("plan_code", None)
    enriched.setdefault("org_role", "ADMIN" if user.get("role") == "admin" else "VIEWER")

    try:
        cursor.execute(
            "SELECT to_regclass('public.org_memberships') AS mems, to_regclass('public.organizations') AS orgs"
        )
        tbls = cursor.fetchone()
        if not tbls or not tbls.get("mems") or not tbls.get("orgs"):
            return enriched

        cursor.execute(
            """
            SELECT o.org_id::text, o.name AS org_name, o.plan_code, m.role AS org_role
            FROM org_memberships m
            JOIN organizations o ON o.org_id = m.org_id
            WHERE m.user_id = %s::uuid
            LIMIT 1
            """,
            (user["user_id"],),
        )
        org_row = cursor.fetchone()
        if org_row:
            enriched["org_id"] = org_row["org_id"]
            enriched["org_name"] = org_row["org_name"]
            enriched["plan_code"] = org_row["plan_code"]
            enriched["org_role"] = org_row["org_role"]
    except Exception:
        pass
    return enriched


def get_current_user(token: str = Depends(oauth2_scheme)):
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = jwt.decode(
            token,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
        )

        user_id = payload.get("sub")
        token_version = payload.get("ver")

        if not user_id or token_version is None:
            raise credentials_error

    except JWTError:
        raise credentials_error

    with get_app_connection() as conn:
        with conn.cursor() as cursor:
            supports_ver = has_token_version_column(cursor)
            if supports_ver:
                cursor.execute(
                    """
                    SELECT user_id::text, email, role, is_active,
                           COALESCE(token_version, 1) AS token_version
                    FROM users
                    WHERE user_id = %s::uuid
                    """,
                    (user_id,),
                )
            else:
                cursor.execute(
                    """
                    SELECT user_id::text, email, role, is_active,
                           1 AS token_version
                    FROM users
                    WHERE user_id = %s::uuid
                    """,
                    (user_id,),
                )
            user = cursor.fetchone()
            if (
                not user
                or not user["is_active"]
                or user["token_version"] != token_version
            ):
                raise credentials_error
            user = _attach_org_context(cursor, user)

    return user


def require_roles(*allowed_roles: str):
    allowed = {r.upper() for r in allowed_roles}

    def _dependency(current_user=Depends(get_current_user)):
        org_role = str(current_user.get("org_role") or ("ADMIN" if current_user.get("role") == "admin" else "VIEWER")).upper()
        if org_role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{org_role}' is not authorized for this action. Required: {sorted(allowed)}",
            )
        return current_user

    return _dependency


def require_admin(current_user=Depends(get_current_user)):
    org_role = str(current_user.get("org_role") or "").upper()
    if current_user["role"] != "admin" and org_role != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required",
        )

    return current_user