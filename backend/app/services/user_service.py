from __future__ import annotations

from typing import Callable, Optional

from sqlalchemy import func, or_

from app.extensions import db
from app.models import User, utc_now


def get_user_by_id(user_id: int) -> Optional[User]:
    return db.session.get(User, user_id)


def get_student_by_id(user_id: int) -> Optional[User]:
    user = get_user_by_id(user_id)
    return user if user and user.role == "student" else None


def find_user_by_username_and_role(username: str, role: str = "student") -> Optional[User]:
    identifier = username.strip().lower()
    return User.query.filter(
        User.role == role,
        or_(
            func.lower(User.username) == identifier,
            func.lower(User.email) == identifier,
            func.lower(User.roll_number) == identifier,
        ),
    ).first()


def find_user_by_identifier(identifier: str) -> Optional[User]:
    identifier = identifier.strip().lower()
    return User.query.filter(
        or_(
            func.lower(User.email) == identifier,
            func.lower(User.username) == identifier,
            func.lower(User.roll_number) == identifier,
        )
    ).first()


def is_username_available(username: str, exclude_user_id: int | None = None) -> bool:
    query = User.query.filter_by(username=username)
    if exclude_user_id:
        query = query.filter(User.id != exclude_user_id)
    return query.first() is None


def is_roll_number_available(roll_number: str, exclude_user_id: int | None = None) -> bool:
    normalized = roll_number.strip().lower()
    query = User.query.filter(or_(User.roll_number == normalized, User.username == normalized))
    if exclude_user_id:
        query = query.filter(User.id != exclude_user_id)
    return query.first() is None


def is_email_available(email: str, exclude_user_id: int | None = None) -> bool:
    query = User.query.filter_by(email=email)
    if exclude_user_id:
        query = query.filter(User.id != exclude_user_id)
    return query.first() is None


def authenticate_user(username: str, password: str, role: str = "student") -> Optional[User]:
    user = find_user_by_username_and_role(username, role)
    if not user or not user.check_password(password) or user.status != "active":
        return None
    return user


def register_student(
    full_name: str,
    username: str,
    phone_number: str,
    email: str,
    password: str,
    *,
    roll_number: str | None = None,
) -> User:
    normalized_roll = (roll_number or username).strip().lower()
    user = User(
        username=normalized_roll,
        roll_number=normalized_roll,
        role="student",
        full_name=full_name,
        phone_number=phone_number.strip(),
        email=email,
        email_verified=False,
        verification_status="pending",
        warning_count=0,
        status="active",
        created_at=utc_now(),
    )
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return user


def record_user_login(user: User) -> User:
    user.last_login_at = utc_now()
    db.session.commit()
    return user


def update_student_profile(
    user: User,
    full_name: str,
    phone_number: str,
    email: str,
    profile_image: str | None = None,
    send_verification_callback: Callable[[User], None] | None = None,
) -> tuple[bool, str]:
    user.full_name = full_name.strip() or user.full_name
    user.phone_number = phone_number.strip()
    normalized_email = email.strip().lower()

    if normalized_email and normalized_email != (user.email or ""):
        if not is_email_available(normalized_email, exclude_user_id=user.id):
            return False, "That email is already in use."
        user.email = normalized_email
        user.email_verified = False
        if send_verification_callback:
            send_verification_callback(user)
        message = "Profile saved. A new verification link was sent."
    else:
        message = "Profile saved."

    if profile_image:
        user.profile_image = profile_image

    user.updated_at = utc_now()
    db.session.commit()
    return True, message


def set_user_status(user: User, status: str) -> User:
    user.status = status
    user.updated_at = utc_now()
    db.session.commit()
    return user


def change_student_status(user_id: int, status: str) -> Optional[User]:
    user = get_student_by_id(user_id)
    if not user:
        return None
    return set_user_status(user, status)


def suspend_user(user: User) -> User:
    return set_user_status(user, "suspended")


def activate_user(user: User) -> User:
    return set_user_status(user, "active")


def delete_student_by_id(user_id: int) -> Optional[User]:
    user = get_student_by_id(user_id)
    if not user:
        return None

    db.session.delete(user)
    db.session.commit()
    return user
