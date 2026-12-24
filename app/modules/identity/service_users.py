"""Managing users: create, edit, lock, reset passwords."""

from sqlalchemy.orm import Session

from app.modules.identity import sessions
from app.modules.identity.models import User
from app.modules.identity.passwords import Passwords, generate_temporary


def reset_password(db: Session, passwords: Passwords, user: User) -> str:
    """Give the user a new temporary password (returned once), force a change, end every session."""
    temporary = generate_temporary()
    user.password_hash = passwords.hash(temporary)
    user.must_change_password = True
    db.commit()
    sessions.revoke_all(db, user.id)
    return temporary
