"""Tests for term dates and registration windows (FR-20, UC-20)."""
import csv
import os
import shutil
from datetime import datetime

import pytest
from flask import Flask
from flask.testing import FlaskClient

from app import create_app
from models.term_model import TermModel, TermSetupError, count_earned_credits

SEED_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "data")

# The sample data has: Spring 2027 window 1 open 2026-11-15..2026-12-31 for 15+ credits,
# window 2 open 2027-01-03..2027-02-18 for everyone.
TODAY = datetime(2026, 12, 2, 12, 0)

ACCOUNTS = {
    "student": ("student1001@planner.test", "Student-1001"),
    "weak_student": ("student1002@planner.test", "Student-1002"),
    "chair": ("chair3001@planner.test", "Chair-3001"),
    "admin": ("admin9001@planner.test", "Admin-9001"),
    "advisor": ("advisor2001@planner.test", "Advisor-2001"),
}


@pytest.fixture
def data_dir(tmp_path) -> str:
    target = tmp_path / "data"
    shutil.copytree(SEED_DIR, target, ignore=shutil.ignore_patterns("audit_logs.csv"))
    return str(target)


@pytest.fixture
def app(data_dir: str) -> Flask:
    return create_app({"TESTING": True, "DATA_DIR": data_dir, "DEMO_STUDENT_ID": None, "FIXED_NOW": TODAY})


def signed_in_as(app: Flask, who: str) -> FlaskClient:
    email, password = ACCOUNTS[who]
    client = app.test_client()
    client.post("/login", data={"email": email, "password": password})
    return client


def last_audit_event(data_dir: str) -> str:
    with open(os.path.join(data_dir, "audit_logs.csv"), newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))[-1]["event_type"]


# ----- earned credits -----


def test_earned_credits_count_passed_courses_only(data_dir: str) -> None:
    assert count_earned_credits(data_dir, 1001) == 21
    assert count_earned_credits(data_dir, 1002) == 8   # a D still earns credit
    assert count_earned_credits(data_dir, 1003) == 0   # no history


# ----- who may register -----


def test_open_window_and_enough_credits_allows_registration(data_dir: str) -> None:
    check = TermModel(data_dir).check_registration(4, 21, TODAY)
    assert check.allowed and "open until 2026-12-31 23:59" in check.reason


def test_too_few_credits_is_blocked(data_dir: str) -> None:
    check = TermModel(data_dir).check_registration(4, 8, TODAY)
    assert not check.allowed and "15 or more" in check.reason


def test_before_the_window_opens_is_blocked(data_dir: str) -> None:
    check = TermModel(data_dir).check_registration(5, 30, TODAY)
    assert not check.allowed and "opens on 2027-05-02 09:00" in check.reason


def test_after_the_window_closes_is_blocked(data_dir: str) -> None:
    check = TermModel(data_dir).check_registration(4, 30, datetime(2027, 2, 19, 0, 0))
    assert not check.allowed and check.reason == "Registration is closed."


def test_term_without_windows_is_blocked(data_dir: str) -> None:
    check = TermModel(data_dir).check_registration(3, 30, TODAY)
    assert not check.allowed and "No registration window" in check.reason


# ----- term dates -----


def test_valid_term_dates_are_saved(data_dir: str) -> None:
    term = TermModel(data_dir).change_term_dates(5, "2027-06-21", "2027-08-15", "2027-06-30")
    assert str(term.end_date) == "2027-08-15" and str(term.add_drop_deadline) == "2027-06-30"
    with open(os.path.join(data_dir, "terms.csv"), encoding="utf-8") as handle:
        assert handle.readline().strip() == "term_id,name,start_date,end_date,status"


@pytest.mark.parametrize(
    "start,end,deadline,reason",
    [
        ("2027-08-15", "2027-06-21", "2027-07-01", "start date must be before"),
        ("2027-06-21", "2027-08-15", "2027-09-01", "must be between"),
        ("2027-05-01", "2027-08-15", "2027-06-30", "overlap with Spring 2027"),
        ("21/06/2027", "2027-08-15", "2027-06-30", "YYYY-MM-DD"),
    ],
)
def test_invalid_term_dates_are_refused(data_dir: str, start, end, deadline, reason) -> None:
    with pytest.raises(TermSetupError, match=reason):
        TermModel(data_dir).change_term_dates(5, start, end, deadline)


# ----- registration windows -----


def test_window_for_other_students_at_the_same_time_is_accepted(data_dir: str) -> None:
    window = TermModel(data_dir).add_registration_window(4, "2026-11-20 09:00", "2026-12-20 23:59", "0", "14")
    assert window.window_id == 4 and window.credit_range == "0 to 14"


@pytest.mark.parametrize(
    "opens,closes,low,high,reason",
    [
        ("2026-12-10 09:00", "2026-12-01 09:00", "0", "", "open before it closes"),
        ("2027-02-01 09:00", "2027-03-01 09:00", "0", "", "add/drop deadline"),
        ("2026-11-20 09:00", "2026-12-20 23:59", "30", "10", "must not be below"),
        ("2026-11-20 09:00", "2026-12-20 23:59", "20", "", "overlaps window 1"),
        ("2026-11-20 09:00", "2026-12-20 23:59", "-1", "", "whole number"),
    ],
)
def test_invalid_window_is_refused(data_dir: str, opens, closes, low, high, reason) -> None:
    with pytest.raises(TermSetupError, match=reason):
        TermModel(data_dir).add_registration_window(4, opens, closes, low, high)


def test_removing_unknown_window_is_refused(data_dir: str) -> None:
    with pytest.raises(TermSetupError, match="Unknown"):
        TermModel(data_dir).remove_registration_window(99)


# ----- pages and roles -----


def test_student_sees_open_window(app: Flask) -> None:
    page = signed_in_as(app, "student").get("/registration").data.decode()
    assert "Earned credits: <strong>21</strong>" in page and "Yes" in page


def test_student_with_few_credits_is_told_why(app: Flask) -> None:
    page = signed_in_as(app, "weak_student").get("/registration").data.decode()
    assert "15 or more earned credits. You have 8." in page


def test_unreadable_windows_block_registration(app: Flask, data_dir: str) -> None:
    client = signed_in_as(app, "student")
    os.remove(os.path.join(data_dir, "registration_windows.csv"))
    response = client.get("/registration")
    assert response.status_code == 500 and "not allowed" in response.data.decode()


def test_term_settings_need_sign_in(app: Flask) -> None:
    assert app.test_client().get("/admin/terms").status_code == 401


@pytest.mark.parametrize("who", ["student", "advisor"])
def test_term_settings_are_denied_to_other_roles(app: Flask, data_dir: str, who: str) -> None:
    assert signed_in_as(app, who).get("/admin/terms").status_code == 403
    assert last_audit_event(data_dir) == "ACCESS_DENIED"


@pytest.mark.parametrize("who", ["admin", "chair"])
def test_admin_and_chair_open_term_settings(app: Flask, who: str) -> None:
    response = signed_in_as(app, who).get("/admin/terms")
    assert response.status_code == 200 and "Spring 2027" in response.data.decode()


def test_window_added_from_page_is_saved_and_audited(app: Flask, data_dir: str) -> None:
    form = {"term_id": "4", "opens_at": "2026-11-20T09:00", "closes_at": "2026-12-20T23:59",
            "min_earned_credits": "0", "max_earned_credits": "14"}
    response = signed_in_as(app, "admin").post("/admin/terms/windows/add", data=form, follow_redirects=True)

    assert "Registration window 4 added." in response.data.decode()
    assert last_audit_event(data_dir) == "REGISTRATION_WINDOW_ADDED"


def test_bad_term_dates_from_page_show_reason(app: Flask) -> None:
    form = {"start_date": "2027-08-15", "end_date": "2027-06-21", "add_drop_deadline": "2027-07-01"}
    response = signed_in_as(app, "admin").post("/admin/terms/5/dates", data=form)
    assert response.status_code == 400 and "start date must be before" in response.data.decode()


def test_term_dates_change_is_audited(app: Flask, data_dir: str) -> None:
    form = {"start_date": "2027-06-21", "end_date": "2027-08-15", "add_drop_deadline": "2027-06-30"}
    signed_in_as(app, "admin").post("/admin/terms/5/dates", data=form)
    assert last_audit_event(data_dir) == "TERM_DATES_CHANGED"


def test_window_removed_from_page_is_audited(app: Flask, data_dir: str) -> None:
    signed_in_as(app, "admin").post("/admin/terms/windows/3/remove")
    assert len(TermModel(data_dir).get_registration_windows()) == 2
    assert last_audit_event(data_dir) == "REGISTRATION_WINDOW_REMOVED"
