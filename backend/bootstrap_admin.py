from getpass import getpass
from app.database import get_app_connection
from app.core.security import hash_password
from app.schemas.auth import UserRegister

email = input("Administrator email: ").strip()
password = getpass("Create password (minimum 12 characters): ")
confirm = getpass("Confirm password: ")

if password != confirm:
    raise SystemExit("Passwords do not match.")

validated = UserRegister(email=email, password=password)

with get_app_connection() as conn:
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS total FROM users")
        if cur.fetchone()["total"] != 0:
            raise SystemExit("Users already exist. Bootstrap cancelled.")

        cur.execute(
            """
            INSERT INTO users (email, password_hash, role, is_active)
            VALUES (%s, %s, 'admin', TRUE)
            RETURNING email, role, is_active
            """,
            (validated.email, hash_password(password)),
        )
        print("CREATED:", cur.fetchone())

print("Administrator account created successfully.")
