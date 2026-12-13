
from getpass import getpass

from sqlalchemy import select

from app.core.auth_security import hash_password
from app.db.session import SessionLocal
from app.models.user import User


def main():
    db = SessionLocal()

    try:
        existing = db.scalar(
            select(User).where(
                User.role == "admin",
                User.is_active.is_(True),
            )
        )

        if existing:
            print(
                f"Admin aktif sudah tersedia: {existing.email}"
            )
            return

        email = input("Email admin: ").strip().lower()
        full_name = input("Nama admin: ").strip()
        password = getpass(
            "Password admin (minimal 8 karakter): "
        )

        if not email:
            raise SystemExit("Email wajib diisi.")

        if len(full_name) < 2:
            raise SystemExit("Nama minimal 2 karakter.")

        if len(password) < 8:
            raise SystemExit(
                "Password minimal 8 karakter."
            )

        duplicate = db.scalar(
            select(User).where(
                User.email == email
            )
        )

        if duplicate:
            raise SystemExit(
                "Email sudah digunakan oleh akun lain."
            )

        user = User(
            email=email,
            full_name=full_name,
            password_hash=hash_password(password),
            role="admin",
            is_active=True,
        )

        db.add(user)
        db.commit()

        print("Admin pertama berhasil dibuat.")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
