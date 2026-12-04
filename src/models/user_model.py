"""User accounts and sign-in (FR-19, NFR-02).

Passwords are never stored. users.csv keeps only a salted hash of each password.
"""
from dataclasses import dataclass
from typing import List, Optional

from werkzeug.security import check_password_hash

from models.csv_store import DataSourceError, read_rows

ACTIVE = "ACTIVE"


@dataclass(frozen=True)
class User:
    user_id: int
    email: str
    first_name: str
    last_name: str
    status: str
    role_code: str
    password_hash: str

    @property
    def full_name(self) -> str:
        return self.first_name + " " + self.last_name

    @property
    def is_active(self) -> bool:
        return self.status == ACTIVE


class UserModel:
    def __init__(self, data_dir: str) -> None:
        self.data_dir = data_dir

    def get_all_users(self) -> List[User]:
        users = []
        try:
            for row in read_rows(self.data_dir, "users.csv"):
                users.append(
                    User(
                        user_id=int(row["user_id"]),
                        email=row["email"].strip().lower(),
                        first_name=row["first_name"].strip(),
                        last_name=row["last_name"].strip(),
                        status=row["status"].strip().upper(),
                        role_code=row["role_code"].strip().upper(),
                        password_hash=row["password_hash"].strip(),
                    )
                )
        except (KeyError, ValueError, AttributeError) as error:
            raise DataSourceError("users.csv has a missing column or a bad value") from error
        return users

    def find_user_by_id(self, user_id: int) -> Optional[User]:
        for user in self.get_all_users():
            if user.user_id == user_id:
                return user
        return None

    def check_email_and_password(self, email: str, password: str) -> Optional[User]:
        """Return the user when the email and password are right and the account is active.

        Every failure returns None, so the sign-in page never reveals which emails exist.
        """
        email = (email or "").strip().lower()
        if email == "" or not password:
            return None

        for user in self.get_all_users():
            if user.email == email:
                if user.is_active and check_password_hash(user.password_hash, password):
                    return user
                return None
        return None
