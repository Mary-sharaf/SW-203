"""Tests for exporting the schedule plan as a PDF (FR-14, UC-14, NFR-04)."""
import os
import shutil
import time
from datetime import datetime

import pytest
from flask import Flask
from flask.testing import FlaskClient

import controllers.schedule_controller as schedule_controller
from app import create_app
from models.schedule_export_model import ScheduleExportModel, make_schedule_pdf

SEED_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "data")


@pytest.fixture
def data_dir(tmp_path) -> str:
    target = tmp_path / "data"
    shutil.copytree(SEED_DIR, target, ignore=shutil.ignore_patterns("audit_logs.csv"))
    return str(target)


@pytest.fixture
def app(data_dir: str) -> Flask:
    return create_app({"TESTING": True, "DATA_DIR": data_dir, "DEMO_STUDENT_ID": None})


def signed_in(app: Flask, email: str, password: str) -> FlaskClient:
    client = app.test_client()
    client.post("/login", data={"email": email, "password": password})
    return client


@pytest.fixture
def student(app: Flask) -> FlaskClient:
    return signed_in(app, "student1001@planner.test", "Student-1001")


# ----- model -----


def test_schedule_rows_come_from_the_catalog(data_dir: str) -> None:
    rows = ScheduleExportModel(data_dir).get_schedule_rows([108, 101])
    assert [row.course_code for row in rows] == ["CSAI102", "CSAI201"]
    assert rows[1].meetings == ["SUN 09:00-10:30", "TUE 09:00-10:30"]


def test_missing_meeting_time_is_shown_as_not_available(data_dir: str) -> None:
    rows = ScheduleExportModel(data_dir).get_schedule_rows([106])
    assert rows[0].meetings == ["SUN time not available"]


def test_pdf_is_a_valid_file_with_the_schedule(data_dir: str) -> None:
    rows = ScheduleExportModel(data_dir).get_schedule_rows([101, 108])
    pdf = make_schedule_pdf("Sara Ahmed", rows, datetime(2026, 12, 2, 10, 0))

    assert pdf.startswith(b"%PDF-1.4") and pdf.rstrip().endswith(b"%%EOF")
    assert b"Data Structures" in pdf and b"Sara Ahmed" in pdf
    assert b"Total credit hours: 6" in pdf
    assert b"not an official registration" in pdf


def test_long_schedule_goes_onto_a_second_page(data_dir: str) -> None:
    rows = ScheduleExportModel(data_dir).get_schedule_rows([101]) * 20  # about 50 lines
    pdf = make_schedule_pdf("Sara Ahmed", rows, datetime(2026, 12, 2))
    assert b"/Count 2" in pdf


# ----- pages and roles -----


def test_empty_schedule_disables_export(student: FlaskClient) -> None:
    page = student.get("/schedule/export").data.decode()
    assert "Your schedule is empty" in page and "disabled" in page


def test_empty_schedule_pdf_is_refused(student: FlaskClient) -> None:
    response = student.get("/schedule/export/pdf")
    assert response.status_code == 400 and "schedule is empty" in response.data.decode()


def test_student_downloads_pdf(student: FlaskClient) -> None:
    response = student.get("/schedule/export/pdf?section=101&section=108")

    assert response.status_code == 200
    assert response.mimetype == "application/pdf"
    assert "schedule-plan.pdf" in response.headers["Content-Disposition"]
    assert response.data.startswith(b"%PDF")


def test_unknown_section_is_refused(student: FlaskClient) -> None:
    response = student.get("/schedule/export/pdf?section=999")
    assert response.status_code == 400 and "Section 999 does not exist" in response.data.decode()


def test_pdf_failure_shows_message(student: FlaskClient, monkeypatch) -> None:
    def broken_pdf(*args):
        raise RuntimeError("disk full")

    monkeypatch.setattr(schedule_controller, "make_schedule_pdf", broken_pdf)
    response = student.get("/schedule/export/pdf?section=101")

    assert response.status_code == 500
    assert "PDF could not be created" in response.data.decode()
    assert not response.data.startswith(b"%PDF")


def test_export_needs_sign_in(app: Flask) -> None:
    assert app.test_client().get("/schedule/export/pdf?section=101").status_code == 401


def test_export_is_denied_to_non_students(app: Flask) -> None:
    admin = signed_in(app, "admin9001@planner.test", "Admin-9001")
    assert admin.get("/schedule/export/pdf?section=101").status_code == 403


def test_export_is_fast_enough(student: FlaskClient) -> None:
    """NFR-04: 95 of 100 exports of up to 6 sections finish within 1.5 seconds."""
    url = "/schedule/export/pdf?section=101&section=103&section=104&section=105&section=106&section=108"
    durations = []
    for _ in range(100):
        start = time.perf_counter()
        assert student.get(url).status_code == 200
        durations.append(time.perf_counter() - start)
    assert sorted(durations)[94] < 1.5
