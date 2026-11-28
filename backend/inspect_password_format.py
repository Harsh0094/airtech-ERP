from sqlalchemy import text

from app.db.session import SessionLocal


db = SessionLocal()

try:
    email = input("Enter the user's email: ")

    result = db.execute(
        text("""
            SELECT password_hash
            FROM users
            WHERE email = :email
            LIMIT 1
        """),
        {"email": email},
    )

    row = result.fetchone()

    if row is None:
        print("User not found.")
    else:
        password_hash = row[0]

        if password_hash:
            print("Hash format prefix:", password_hash[:15])
            print("Hash length:", len(password_hash))
        else:
            print("Password hash is empty.")

finally:
    db.close()