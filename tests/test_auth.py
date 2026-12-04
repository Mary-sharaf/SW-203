"""Tests for sign-in, sign-out and the permission check (FR-19, NFR-02)."""
import csv
import os
import shutil
from typing import Any, Dict, List

import pytest
from flask import Flask, g
from flask.testing import FlaskClient

from app import create_app
from controllers.auth import permission_required
from models.user_model import UserModel

SEED_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "data"
)

# Test passwords of the sample accounts (also listed in src/data/README.md).
PASSWORDS = {
    1001: ("student1001@planner.test", "Student-1001"),
    2001: ("advisor2001@planner.test", "Advisor-2001"),
    9001: ("admin9001@planner.test", "Admin-9001"),
}


@pytest.fixture
def data_dir(tmp_path) -> str:
    """A copy of the sample data, so tests that write never change src/data."""
    target = tmp_path / "data"
    shutil.copytree(SEED_DIR, target, ignore=shutil.ignore_patterns("audit_logs.csv"))
    return str(target)


@pytest.fixture
def auth_app(data_dir: str) -> Flask:
    app = create_app({"TESTING": True, "DATA_DIR": data_dir, "DEMO_STUDENT_ID": None})

    # A test-only route protected by gpa/view: students hold it with scope OWN,
    # advisors with scope ADVISEES, and administrators not at all.
    @app.route("/test/gpa-view")
    @permission_required("gpa", "view")
    def gpa_view() -> str:
        return "scope=" + g.permission_scope

    return app


def sign_in(client: FlaskClient, user_id: int) -> Any:
    email, password = PASSWORDS[user_id]
    return client.post("/login", data={"email": email, "password": password})


def audit_rows(data_dir: str) -> List[Dict[str, str]]:
    path = os.path.join(data_dir, "audit_logs.csv")
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


# ----- UserModel -----


def test_correct_password_signs_in(data_dir: str) -> None:
    user = UserModel(data_dir).check_email_and_password("student1001@planner.test", "Student-1001")
    assert user is not None and user.user_id == 1001 and user.role_code == "STUDENT"


def test_email_is_case_insensitive(data_dir: str) -> None:
    assert UserModel(data_dir).check_email_and_password(" Student1001@Planner.TEST ", "Student-1001")


@pytest.mark.parametrize(
    "email,password",
    [
        ("student1001@planner.test", "wrong"),
        ("nobody@planner.test", "Student-1001"),
        ("", "Student-1001"),
        ("student1001@planner.test", ""),
    ],
)
def test_wrong_credentials_are_refused(data_dir: str, email: str, password: str) -> None:
    assert UserModel(data_dir).check_email_and_password(email, password) is None


def test_inactive_account_cannot_sign_in(data_dir: str) -> None:
    path = os.path.join(data_dir, "users.csv")
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text.replace("Sara,Ahmed,ACTIVE", "Sara,Ahmed,LOCKED"))

    assert UserModel(data_dir).check_email_and_password("student1001@planner.test", "Student-1001") is None


def test_passwords_are_stored_only_as_hashes() -> None:
    with open(os.path.join(SEED_DIR, "users.csv"), encoding="utf-8") as handle:
        text = handle.read()
    for _, password in PASSWORDS.values():
        assert password not in text
    assert "scrypt:" in text


# ----- sign-in pages -----


def test_login_sets_session_user_id_as_int(auth_app: Flask) -> None:
    client = auth_app.test_client()
    response = sign_in(client, 1001)

    assert response.status_code == 302
    with client.session_transaction() as session:
        assert session["user_id"] == 1001


def test_failed_login_shows_generic_message(auth_app: Flask) -> None:
    client = auth_app.test_client()
    response = client.post(
        "/login", data={"email": "student1001@planner.test", "password": "wrong"}
    )

    assert response.status_code == 401
    assert "email or password is incorrect" in response.data.decode()
    with client.session_transaction() as session:
        assert "user_id" not in session


def test_login_redirects_to_safe_next_only(auth_app: Flask) -> None:
    client = auth_app.test_client()
    email, password = PASSWORDS[9001]

    inside = client.post("/login", data={"email": email, "password": password, "next": "/gpa"})
    assert inside.headers["Location"].endswith("/gpa")

    outside = client.post(
        "/login", data={"email": email, "password": password, "next": "//evil.example"}
    )
    assert "evil" not in outside.headers["Location"]


def test_logout_clears_session(auth_app: Flask) -> None:
    client = auth_app.test_client()
    sign_in(client, 1001)
    client.post("/logout")

    with client.session_transaction() as session:
        assert "user_id" not in session


def test_signed_in_name_shown_in_navigation(auth_app: Flask) -> None:
    client = auth_app.test_client()
    sign_in(client, 1001)
    page = client.get("/").data.decode()

    assert "Sara Ahmed" in page and "Sign out" in page


def test_signed_in_student_sees_own_gpa(auth_app: Flask) -> None:
    """Member 1's GPA page reads session["user_id"] set by sign-in."""
    client = auth_app.test_client()
    sign_in(client, 1001)
    response = client.get("/gpa")

    assert response.status_code == 200
    assert "Estimated GPA" in response.data.decode()


# ----- permission check -----


def test_unauthenticated_request_gets_401(auth_app: Flask) -> None:
    response = auth_app.test_client().get("/test/gpa-view")

    assert response.status_code == 401
    assert "sign in" in response.data.decode().lower()


def test_role_without_permission_gets_403_and_is_audited(
    auth_app: Flask, data_dir: str
) -> None:
    client = auth_app.test_client()
    sign_in(client, 9001)  # the administrator role holds no gpa/view permission
    response = client.get("/test/gpa-view")

    assert response.status_code == 403
    assert "scope=" not in response.data.decode()  # no protected data in the denial
    last = audit_rows(data_dir)[-1]
    assert last["event_type"] == "ACCESS_DENIED"
    assert last["user_id"] == "9001"
    assert last["entity_id"] == "gpa:view"


def test_allowed_role_gets_its_scope(auth_app: Flask) -> None:
    student = auth_app.test_client()
    sign_in(student, 1001)
    assert student.get("/test/gpa-view").data.decode() == "scope=OWN"

    advisor = auth_app.test_client()
    sign_in(advisor, 2001)
    assert advisor.get("/test/gpa-view").data.decode() == "scope=ADVISEES"


def test_session_of_unknown_user_counts_as_signed_out(auth_app: Flask) -> None:
    client = auth_app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 4242

    assert client.get("/test/gpa-view").status_code == 401


def test_unreadable_permissions_fail_safe(auth_app: Flask, data_dir: str) -> None:
    client = auth_app.test_client()
    sign_in(client, 2001)
    os.remove(os.path.join(data_dir, "role_permissions.csv"))

    response = client.get("/test/gpa-view")
    assert response.status_code == 500
    assert "scope=" not in response.data.decode()
