"""Tests for the estimated GPA (FR-05, UC-05)."""
import hashlib
import os
import shutil
from decimal import Decimal
from typing import Dict, List, Tuple

import pytest

from app import create_app
from models.csv_store import DataSourceError
from models.gpa_model import GpaModel, round_gpa, weighted_gpa

SEED_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "data"
)


def copy_seed_with(tmp_path, file_name: str, content: str) -> str:
    data_dir = tmp_path / "data"
    shutil.copytree(SEED_DIR, str(data_dir))
    (data_dir / file_name).write_text(content, encoding="utf-8")
    return str(data_dir)


# ---------- Formula and rounding (SRS test cases T1-T5) ----------

@pytest.mark.parametrize(
    "entries, unrounded, displayed",
    [
        ([("4.0", 3), ("3.0", 3), ("2.0", 2)], Decimal("3.125"), Decimal("3.13")),  # T1
        ([("4.0", 3), ("0.0", 3)], Decimal("2"), Decimal("2.00")),  # T2
        ([("3.5", 4)], Decimal("3.5"), Decimal("3.50")),  # T3
        ([("3.0", 4), ("4.0", 2)], Decimal(20) / Decimal(6), Decimal("3.33")),  # T4
    ],
)
def test_weighted_gpa_matches_srs_test_cases(
    entries: List[Tuple[str, int]], unrounded: Decimal, displayed: Decimal
) -> None:
    # AC-05.1: the displayed GPA matches the formula after half-up rounding to 2 places.
    result = weighted_gpa([(Decimal(points), credits) for points, credits in entries])

    assert result == unrounded
    assert round_gpa(result) == displayed


def test_no_entries_gives_no_gpa_without_dividing_by_zero() -> None:
    # T5
    assert weighted_gpa([]) is None


# ---------- GpaModel with the sample data ----------

def test_gpa_of_student_with_history() -> None:
    result = GpaModel(SEED_DIR).calculate(1001)

    # (4.0*3 + 3.3*3 + 3.7*2 + 3.0*4 + 3.0*3 + 3.7*3 + 2.3*3) / 21 = 68.3 / 21 = 3.2523...
    assert result.gpa == Decimal("3.25")
    assert result.total_credits == 21
    assert len(result.included) == 7
    assert result.invalid == ()


def test_gpa_rounds_half_up() -> None:
    # (1.7*3 + 1.0*3 + 3.0*2) / 8 = 14.1 / 8 = 1.7625
    assert GpaModel(SEED_DIR).calculate(1002).gpa == Decimal("1.76")


def test_student_without_history_gets_message_and_no_gpa() -> None:
    result = GpaModel(SEED_DIR).calculate(1003)

    assert result.gpa is None
    assert "No completed courses" in result.message


def test_repeated_course_counts_only_the_latest_attempt(tmp_path) -> None:
    # AC-05.2: excluded courses do not count toward the result.
    data_dir = copy_seed_with(
        tmp_path,
        "completed_courses.csv",
        "student_id,course_id,term_id,grade\n1002,3,1,D\n1002,3,2,B\n",
    )

    result = GpaModel(data_dir).calculate(1002)

    assert result.gpa == Decimal("3.00")
    assert [(c.code, c.grade, c.term_name) for c in result.included] == [
        ("CSAI101", "B", "Spring 2026")
    ]
    assert [(c.code, c.grade) for c in result.excluded] == [("CSAI101", "D")]
    assert "Spring 2026" in result.excluded[0].reason


@pytest.mark.parametrize(
    "file_name, content, expected_reason",
    [
        # T7: grade not on the scale
        (
            "completed_courses.csv",
            "student_id,course_id,term_id,grade\n1001,1,1,A\n1001,3,1,Z\n",
            "grade",
        ),
        # T6: zero credit hours
        (
            "courses.csv",
            "course_id,code,name,credit_hours\n1,MATH101,Calculus I,0\n"
            "3,CSAI101,Introduction to Programming,3\n",
            "credit hours",
        ),
        # T6: non-numeric credit hours
        (
            "courses.csv",
            "course_id,code,name,credit_hours\n1,MATH101,Calculus I,three\n"
            "3,CSAI101,Introduction to Programming,3\n",
            "credit hours",
        ),
    ],
)
def test_invalid_record_gives_no_gpa_and_names_the_record(
    tmp_path, file_name: str, content: str, expected_reason: str
) -> None:
    data_dir = copy_seed_with(tmp_path, file_name, content)
    if file_name == "courses.csv":
        (tmp_path / "data" / "completed_courses.csv").write_text(
            "student_id,course_id,term_id,grade\n1001,1,1,A\n1001,3,1,B\n", encoding="utf-8"
        )

    result = GpaModel(data_dir).calculate(1001)

    assert result.gpa is None
    assert len(result.invalid) == 1
    assert expected_reason in result.invalid[0].reason


def test_two_attempts_in_the_same_semester_are_invalid(tmp_path) -> None:
    # Which grade counts would depend on row order, so no GPA is shown (GR-1).
    data_dir = copy_seed_with(
        tmp_path,
        "completed_courses.csv",
        "student_id,course_id,term_id,grade\n1001,1,1,A\n1001,1,1,C\n",
    )

    result = GpaModel(data_dir).calculate(1001)

    assert result.gpa is None
    assert "same semester" in result.invalid[0].reason


def test_course_with_blank_name_is_listed_as_invalid(tmp_path) -> None:
    data_dir = copy_seed_with(
        tmp_path,
        "courses.csv",
        "course_id,code,name,credit_hours\n1,MATH101,,3\n3,CSAI101,Introduction to Programming,3\n",
    )
    (tmp_path / "data" / "completed_courses.csv").write_text(
        "student_id,course_id,term_id,grade\n1001,1,1,A\n1001,3,1,B\n", encoding="utf-8"
    )

    result = GpaModel(data_dir).calculate(1001)

    assert result.gpa is None
    assert result.invalid[0].record.startswith("MATH101")


def test_missing_credit_column_raises_data_source_error(tmp_path) -> None:
    data_dir = copy_seed_with(tmp_path, "courses.csv", "course_id,code,name\n1,MATH101,Calculus I\n")

    with pytest.raises(DataSourceError):
        GpaModel(data_dir).calculate(1001)


def test_record_for_unknown_course_or_term_is_invalid(tmp_path) -> None:
    data_dir = copy_seed_with(
        tmp_path,
        "completed_courses.csv",
        "student_id,course_id,term_id,grade\n1001,77,1,A\n1001,1,99,B\n",
    )

    result = GpaModel(data_dir).calculate(1001)

    assert result.gpa is None
    assert len(result.invalid) == 2


def test_missing_history_file_raises_data_source_error(tmp_path) -> None:
    data_dir = tmp_path / "data"
    shutil.copytree(SEED_DIR, str(data_dir))
    os.remove(str(data_dir / "completed_courses.csv"))

    with pytest.raises(DataSourceError):
        GpaModel(str(data_dir)).calculate(1001)


# ---------- Controller and view ----------

def test_gpa_page_shows_estimate_courses_and_notice(client) -> None:
    response = client.get("/gpa")
    page = response.data.decode()

    assert response.status_code == 200
    assert "3.25" in page
    assert "MATH101" in page and "21" in page
    assert "not your official GPA" in page  # AC-05.4


def test_gpa_page_for_student_without_history() -> None:
    client = create_app({"TESTING": True, "DEMO_STUDENT_ID": 1003}).test_client()

    page = client.get("/gpa").data.decode()

    assert "No completed courses" in page
    assert "Estimated GPA:" not in page


def test_gpa_page_lists_invalid_records_without_a_gpa(tmp_path) -> None:
    data_dir = copy_seed_with(
        tmp_path, "completed_courses.csv", "student_id,course_id,term_id,grade\n1001,1,1,Z\n"
    )
    client = create_app(
        {"TESTING": True, "DATA_DIR": data_dir, "DEMO_STUDENT_ID": 1001}
    ).test_client()

    page = client.get("/gpa").data.decode()

    assert "GPA cannot be calculated" in page
    assert "MATH101" in page
    assert "Estimated GPA:" not in page


def test_gpa_page_without_student_asks_to_sign_in() -> None:
    response = create_app({"TESTING": True, "DEMO_STUDENT_ID": None}).test_client().get("/gpa")

    assert response.status_code == 401
    assert b"Sign in" in response.data


def test_gpa_page_data_failure_shows_retry(tmp_path) -> None:
    client = create_app(
        {"TESTING": True, "DATA_DIR": str(tmp_path), "DEMO_STUDENT_ID": 1001}
    ).test_client()

    response = client.get("/gpa")

    assert response.status_code == 500
    assert b"Retry" in response.data


def file_hashes() -> Dict[str, str]:
    hashes = {}
    for name in sorted(os.listdir(SEED_DIR)):
        with open(os.path.join(SEED_DIR, name), "rb") as handle:
            hashes[name] = hashlib.sha256(handle.read()).hexdigest()
    return hashes


def test_calculating_gpa_does_not_change_data_files(client) -> None:
    # AC-05.3 / GR-3
    before = file_hashes()

    client.get("/gpa")

    assert file_hashes() == before
