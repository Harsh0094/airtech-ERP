"""Create the first Admin user.

POST /auth/register is Admin-only (PRD §4), so a fresh database needs one Admin
created out of band. Run from backend/ after migrating:

    python scripts/create_admin.py --name "Jane Admin" --email admin@example.com

The password is read from the AIRTECH_ADMIN_PASSWORD environment variable, or
prompted for when that is not set.
"""
from pathlib import Path
import argparse
import getpass
import os
import sys
from uuid import uuid4

backend_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(backend_root))

import psycopg


def create_admin(database_url, name, email, password):
    """Insert an active Admin user. Returns the new user_id, or None if the email exists."""
    from app.modules.auth.security import hash_password

    if database_url.startswith("postgresql+psycopg://"):
        database_url = database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(database_url) as connection:
        if connection.execute("SELECT 1 FROM users WHERE email=%s", (email,)).fetchone():
            return None
        user_id = str(uuid4())
        connection.execute(
            """INSERT INTO users (user_id,name,email,role,password_hash,status,created_at,updated_at)
               VALUES (%s,%s,%s,'Admin',%s,'Active',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)""",
            (user_id, name, email, hash_password(password)),
        )
    return user_id


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--name", required=True)
    parser.add_argument("--email", required=True)
    args = parser.parse_args()

    from app.core.config import settings

    if not settings.DATABASE_URL:
        raise SystemExit("DATABASE_URL is missing. Set it in backend/.env first.")
    password = os.environ.get("AIRTECH_ADMIN_PASSWORD")
    if not password:
        password = getpass.getpass("Admin password: ")
        if password != getpass.getpass("Repeat password: "):
            raise SystemExit("Passwords do not match.")
    if len(password) < 8:
        raise SystemExit("Use a password of at least 8 characters.")
    user_id = create_admin(settings.DATABASE_URL, args.name, args.email, password)
    if user_id is None:
        raise SystemExit(f"A user with email {args.email} already exists.")
    print(f"Created Admin {args.email} ({user_id})")


if __name__ == "__main__":
    main()
