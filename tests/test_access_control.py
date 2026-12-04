"""Tests for role-permission management (FR-19, UC-19)."""
import csv
import os
import shutil
from typing import Dict, List

import pytest
from flask import Flask
from flask.testing import FlaskClient

from app import create_app
from models.access_control_model import AccessControlModel, PermissionChangeError

SEED_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "data"
)


@pytest.fixture
def data_dir(tmp_path) -> str:
    target = tmp_path / "data"
    shutil.copytree(SEED_DIR, target, ignore=shutil.ignore_patterns("audit_logs.csv"))
    return str(target)


@pytest.fixture
def app(data_dir: str) -> Flask:
    return create_app({"TESTING": True, "DATA_DIR": data_dir, "DEMO_STUDENT_ID": None})


def client_as(app: Flask, email: str, password: str) -> FlaskClient:
    client = app.test_client()
    client.post("/login", data={"email": email, "password": password})
    return client


@pytest.fixture
def admin(app: Flask) -> FlaskClient:
    return client_as(app, "admin9001@planner.test", "Admin-9001")


def audit_rows(data_dir: str) -> List[Dict[str, str]]:
    path = os.path.join(data_dir, "audit_logs.csv")
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


# ----- model -----


def test_seed_mappings_load(data_dir: str) -> None:
    model = AccessControlModel(data_dir)
    assert model.find_allowed_scope("STUDENT", "gpa", "view") == "OWN"
    assert model.find_allowed_scope("ADMIN", "access_control", "manage") == "ALL"


def test_nothing_is_granted_by_default(data_dir: str) -> None:
    model = AccessControlModel(data_dir)
    assert model.find_allowed_scope("STUDENT", "access_control", "manage") is None
    assert model.find_allowed_scope("UNKNOWN_ROLE", "courses", "view") is None
    assert model.find_allowed_scope("STUDENT", "no_such_resource", "view") is None


def test_add_and_take_permission_from_role(data_dir: str) -> None:
    model = AccessControlModel(data_dir)
    model.give_permission_to_role("student", 9)  # role code is not case sensitive
    assert model.find_allowed_scope("STUDENT", "audit_log", "view") == "ALL"

    model.take_permission_from_role("STUDENT", 9)
    assert model.find_allowed_scope("STUDENT", "audit_log", "view") is None


@pytest.mark.parametrize(
    "role,permission_id,reason",
    [
        ("GHOST", 1, "Unknown role"),
        ("STUDENT", 999, "Unknown permission"),
        ("STUDENT", 1, "already has"),
    ],
)
def test_invalid_mapping_is_rejected(
    data_dir: str, role: str, permission_id: int, reason: str
) -> None:
    with pytest.raises(PermissionChangeError, match=reason):
        AccessControlModel(data_dir).give_permission_to_role(role, permission_id)


def test_removing_missing_mapping_is_rejected(data_dir: str) -> None:
    with pytest.raises(PermissionChangeError, match="does not have"):
        AccessControlModel(data_dir).take_permission_from_role("STUDENT", 6)


def test_last_manage_access_mapping_cannot_be_removed(data_dir: str) -> None:
    model = AccessControlModel(data_dir)
    with pytest.raises(PermissionChangeError, match="lock every administrator out"):
        model.take_permission_from_role("ADMIN", 6)

    model.give_permission_to_role("CHAIR", 6)  # with a second manager it can be removed
    model.take_permission_from_role("ADMIN", 6)
    assert model.find_allowed_scope("ADMIN", "access_control", "manage") is None


# ----- page -----


def test_admin_sees_mappings(admin: FlaskClient) -> None:
    response = admin.get("/admin/access")
    page = response.data.decode()

    assert response.status_code == 200
    assert "Access Control" in page
    assert "System Administrator" in page and "access_control" in page


def test_page_requires_sign_in(app: Flask) -> None:
    assert app.test_client().get("/admin/access").status_code == 401


@pytest.mark.parametrize(
    "email,password",
    [
        ("student1001@planner.test", "Student-1001"),
        ("advisor2001@planner.test", "Advisor-2001"),
    ],
)
def test_non_admin_gets_403(app: Flask, data_dir: str, email: str, password: str) -> None:
    client = client_as(app, email, password)

    assert client.get("/admin/access").status_code == 403
    assert client.post(
        "/admin/access/add", data={"role_code": "STUDENT", "permission_id": "6"}
    ).status_code == 403
    assert AccessControlModel(data_dir).find_allowed_scope("STUDENT", "access_control", "manage") is None
    assert audit_rows(data_dir)[-1]["event_type"] == "ACCESS_DENIED"


def test_grant_from_page_is_saved_and_audited(admin: FlaskClient, data_dir: str) -> None:
    response = admin.post(
        "/admin/access/add",
        data={"role_code": "ADVISOR", "permission_id": "9"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert "granted to Academic Advisor" in response.data.decode()
    assert AccessControlModel(data_dir).find_allowed_scope("ADVISOR", "audit_log", "view") == "ALL"
    last = audit_rows(data_dir)[-1]
    assert last["event_type"] == "ROLE_PERMISSION_ADDED"
    assert last["user_id"] == "9001" and last["entity_id"] == "ADVISOR:9"


def test_remove_from_page_is_saved_and_audited(admin: FlaskClient, data_dir: str) -> None:
    response = admin.post(
        "/admin/access/remove",
        data={"role_code": "STUDENT", "permission_id": "4"},
        follow_redirects=True,
    )

    assert "removed from Student" in response.data.decode()
    assert AccessControlModel(data_dir).find_allowed_scope("STUDENT", "gpa", "view") is None
    assert audit_rows(data_dir)[-1]["event_type"] == "ROLE_PERMISSION_REMOVED"


@pytest.mark.parametrize(
    "form,message",
    [
        ({"role_code": "STUDENT", "permission_id": "abc"}, "Select a permission"),
        ({"role_code": "GHOST", "permission_id": "1"}, "Unknown role"),
        ({"role_code": "STUDENT", "permission_id": "1"}, "already has"),
    ],
)
def test_invalid_grant_shows_reason_and_changes_nothing(
    admin: FlaskClient, data_dir: str, form: Dict[str, str], message: str
) -> None:
    before = AccessControlModel(data_dir).get_role_permissions()
    response = admin.post("/admin/access/add", data=form)

    assert response.status_code == 400
    assert message in response.data.decode()
    assert AccessControlModel(data_dir).get_role_permissions() == before
    assert not any(row["event_type"].startswith("ROLE_PERMISSION") for row in audit_rows(data_dir))


def test_access_link_shown_to_admin_only(app: Flask, admin: FlaskClient) -> None:
    assert "Access Control" in admin.get("/").data.decode()
    student = client_as(app, "student1001@planner.test", "Student-1001")
    assert "Access Control" not in student.get("/").data.decode()
