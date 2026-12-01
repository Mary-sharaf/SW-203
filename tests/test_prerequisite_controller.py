"""Tests for the prerequisite check page (FR-02, UC-02)."""
import hashlib
import os
from typing import Any, Dict

from flask.testing import FlaskClient

from app import create_app

SEED_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "data"
)


def make_client(**config: Any) -> FlaskClient:
    return create_app({"TESTING": True, **config}).test_client()


def test_page_without_course_shows_course_selection(client) -> None:
    response = client.get("/prerequisites")
    page = response.data.decode()

    assert response.status_code == 200
    assert "Select a course" in page
    assert "CSAI202 - Algorithms" in page  # course dropdown is filled


def test_satisfied_result_lists_met_prerequisites(client) -> None:
    page = client.get("/prerequisites?course=CSAI201").data.decode()

    assert "Satisfied" in page
    assert "CSAI102" in page and "Met" in page


def test_not_satisfied_result_lists_unmet_prerequisites(client) -> None:
    page = client.get("/prerequisites?course=CSAI202").data.decode()

    assert "Not satisfied" in page
    assert "Not met" in page and "CSAI201" in page


def test_course_without_prerequisites_says_none_required(client) -> None:
    page = client.get("/prerequisites?course=MATH101").data.decode()

    assert "Satisfied" in page
    assert "No prerequisites are required" in page


def test_student_without_history_sees_cannot_be_determined_with_notice() -> None:
    page = make_client(DEMO_STUDENT_ID=1003).get("/prerequisites?course=CSAI201").data.decode()

    assert "Cannot be determined" in page
    assert "completed-course history" in page


def test_signed_in_student_from_session_is_used() -> None:
    client = make_client(DEMO_STUDENT_ID=1001)
    with client.session_transaction() as session:
        session["user_id"] = 1003

    page = client.get("/prerequisites?course=CSAI201").data.decode()

    assert "Cannot be determined" in page


def test_no_student_asks_to_sign_in() -> None:
    response = make_client(DEMO_STUDENT_ID=None).get("/prerequisites?course=CSAI201")

    assert response.status_code == 401
    assert b"Sign in" in response.data


def test_demo_student_is_off_by_default() -> None:
    # Without an explicit setting, nobody's grades are shown to a visitor who is not signed in.
    response = create_app({"TESTING": True}).test_client().get("/prerequisites?course=CSAI201")

    assert response.status_code == 401


def test_invalid_session_user_id_is_ignored() -> None:
    for bad_value in ("1003", 0, -5):
        client = make_client(DEMO_STUDENT_ID=None)
        with client.session_transaction() as session:
            session["user_id"] = bad_value

        assert client.get("/prerequisites?course=CSAI201").status_code == 401


def test_unknown_course_shows_not_found(client) -> None:
    response = client.get("/prerequisites?course=BIO999")

    assert response.status_code == 404
    assert b"is not in the course catalog" in response.data


def test_invalid_course_code_shows_validation_message(client) -> None:
    response = client.get("/prerequisites?course=%3Cscript%3E")

    assert response.status_code == 400
    assert b"Enter a valid course code" in response.data
    assert b"<script>" not in response.data


def test_data_failure_shows_error_and_no_result(tmp_path) -> None:
    # AC-02.6
    response = make_client(DATA_DIR=str(tmp_path)).get("/prerequisites?course=CSAI201")

    assert response.status_code == 500
    assert b"Retry" in response.data
    assert b"Satisfied" not in response.data


def test_section_details_link_to_prerequisite_check(client) -> None:
    page = client.get("/sections/101").data.decode()

    assert 'href="/prerequisites?course=CSAI201"' in page


def file_hashes() -> Dict[str, str]:
    hashes = {}
    for name in sorted(os.listdir(SEED_DIR)):
        with open(os.path.join(SEED_DIR, name), "rb") as handle:
            hashes[name] = hashlib.sha256(handle.read()).hexdigest()
    return hashes


def test_checking_prerequisites_does_not_change_data_files(client) -> None:
    # AC-02.5 / GR-3
    before = file_hashes()

    client.get("/prerequisites?course=CSAI202")

    assert file_hashes() == before
