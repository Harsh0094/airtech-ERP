from getpass import getpass

from app.db.session import SessionLocal
from app.modules.auth.service import get_user_by_email
from app.modules.auth.security import verify_password


email = input("Enter user email: ").strip()
password = getpass("Enter password (hidden): ")

db = SessionLocal()

try:
    user = get_user_by_email(db, email)

    print("\n--- Authentication Diagnostic ---")
    print("User found:", user is not None)

    if user is not None:
        print("Account status:", user["status"])

        hashed_password = user["password_hash"]

        print(
            "Hash algorithm:",
            hashed_password.split("$")[0],
        )

        if hashed_password.startswith("pbkdf2_sha256$"):
            parts = hashed_password.split("$")
            print("Hash structure valid:", len(parts) == 4)

            if len(parts) == 4:
                print("Iterations:", parts[1])
                print("Salt length:", len(parts[2]))
                print("Stored digest length:", len(parts[3]))

        result = verify_password(
            password,
            hashed_password,
        )

        print("Password verification:", result)

finally:
    db.close()