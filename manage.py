"""Small account maintenance helper for the BPGC Fee Portal."""
import getpass

from app import app
from extensions import db
from models import User


def main():
    with app.app_context():
        db.create_all()
        username = input("Administrator username [admin]: ").strip() or "admin"
        user = User.query.filter_by(username=username).first()
        if user is None:
            user = User(username=username)
            db.session.add(user)
        password = getpass.getpass("New password (minimum 12 characters): ")
        confirm = getpass.getpass("Confirm password: ")
        if len(password) < 12:
            raise SystemExit("Password must be at least 12 characters.")
        if password != confirm:
            raise SystemExit("Passwords do not match.")
        user.set_password(password)
        user.is_active = True
        db.session.commit()
        print(f"Administrator account '{username}' is ready.")


if __name__ == "__main__":
    main()
