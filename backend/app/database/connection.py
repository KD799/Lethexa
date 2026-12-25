
import os
import psycopg
from dotenv import load_dotenv

load_dotenv()


def get_source_connection():
    try:
        host = (os.getenv("SOURCE_HOST") or "").strip()
        is_local = host.lower() in {"127.0.0.1", "localhost", "::1", "source-db"}
        kwargs = {
            "host": host,
            "port": os.getenv("SOURCE_PORT", "5432"),
            "dbname": os.getenv("SOURCE_DB"),
            "user": os.getenv("SOURCE_READER_USER"),
            "password": os.getenv("SOURCE_READER_PASSWORD"),
            "connect_timeout": 10,
        }
        if not is_local:
            kwargs["sslmode"] = os.getenv("SOURCE_SSLMODE", "require")
        connection = psycopg.connect(**kwargs)
        return connection

    except psycopg.Error as error:
        raise ConnectionError(
            f"PostgreSQL connection failed: {error}"
        ) from error


def test_source_connection():
    connection = get_source_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT current_database(), current_user;"
            )
            result = cursor.fetchone()

        return {
            "connected": True,
            "database": result[0],
            "user": result[1]
        }

    finally:
        connection.close()
