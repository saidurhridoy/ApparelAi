"""Bootstrap a super admin account.

Usage:
    python create_super_admin.py admin@example.com 'strong-password' "Admin Name"

Never hardcode credentials in source — this script takes them as arguments.
"""
import sys
from app.database import SessionLocal, engine, Base
from app import models
from app.auth import get_password_hash


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    email, password = sys.argv[1], sys.argv[2]
    full_name = sys.argv[3] if len(sys.argv) > 3 else "Super Admin"
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        existing = db.query(models.User).filter(models.User.email == email).first()
        if existing:
            existing.role = "super_admin"
            existing.hashed_password = get_password_hash(password)
            db.commit()
            print(f"Updated existing user {email} to super_admin.")
            return
        admin = models.User(email=email, hashed_password=get_password_hash(password), full_name=full_name, role="super_admin")
        db.add(admin)
        db.commit()
        db.add(models.AuditLog(user_id=admin.id, action="bootstrap_super_admin", details=email))
        db.commit()
        print(f"Created super admin {email}.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
