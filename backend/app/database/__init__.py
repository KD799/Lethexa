
import os

import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv

load_dotenv()


def _is_local_host(host: str) -> bool:
    return host.strip().lower() in {"127.0.0.1", "localhost", "::1", "app-db"}


def get_app_connection():
    """
    Connect to the Lethexa application database.
    Supports:
      - Full DATABASE_URL (e.g. Supabase IPv4 Session Pooler URI with sslmode=require)
      - Discrete APP_DB_HOST / APP_DB_PORT / APP_DB_NAME / APP_DB_USER / APP_DB_PASSWORD
    Automatically enables sslmode='require' for non-local hosts.
    """
    database_url = os.getenv("DATABASE_URL", "").strip()
    if database_url:
        kwargs = {"connect_timeout": 10, "row_factory": dict_row}
        if "sslmode=" not in database_url and "127.0.0.1" not in database_url and "localhost" not in database_url:
            kwargs["sslmode"] = os.getenv("APP_DB_SSLMODE", "require")
        return psycopg.connect(database_url, **kwargs)

    database_name = os.getenv("APP_DB_NAME", "lethexa_app").strip()
    if database_name not in {"lethexa_app", "postgres"} and os.getenv("ALLOW_CUSTOM_APP_DB", "false").lower() != "true":
        raise RuntimeError(
            "Invalid application database. Expected 'lethexa_app' or 'postgres' (Supabase)."
        )

    password = os.getenv("APP_DB_PASSWORD")
    if not password:
        raise RuntimeError("APP_DB_PASSWORD (or DATABASE_URL) is missing from environment")

    host = os.getenv("APP_DB_HOST", "localhost").strip()
    connect_kwargs = {
        "host": host,
        "port": int(os.getenv("APP_DB_PORT", "5432")),
        "dbname": database_name,
        "user": os.getenv("APP_DB_USER", "postgres"),
        "password": password,
        "connect_timeout": 10,
        "row_factory": dict_row,
    }
    sslmode = os.getenv("APP_DB_SSLMODE", "").strip()
    if sslmode:
        connect_kwargs["sslmode"] = sslmode
    elif not _is_local_host(host):
        connect_kwargs["sslmode"] = "require"

    return psycopg.connect(**connect_kwargs)


def execute_query(query, params=None, fetch_one=False, fetch_all=False):
    with get_app_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query, params or ())

            if fetch_one:
                return cursor.fetchone()

            if fetch_all:
                return cursor.fetchall()

            return cursor.rowcount


def check_app_database():
    with get_app_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT
                    current_database() AS database_name,
                    current_user AS database_user,
                    version() AS database_version;
            """)
            return cursor.fetchone()
