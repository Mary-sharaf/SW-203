"""Unit tests for prerequisite verification (FR-02) and its helpers."""
import os
import shutil
from typing import List, Tuple

import pytest

from models.csv_store import DataSourceError
from models.grade_scale import grade_points, meets_minimum
from models.history_model import HistoryModel
from models.prerequisite_service import (
    CANNOT_DETERMINE,
    NOT_SATISFIED,
    SATISFIED,
    PrerequisiteResult,
    PrerequisiteService,
)

SEED_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "data"
)


@pytest.fixture
def service() -> PrerequisiteService:
    return PrerequisiteService(SEED_DIR)


def copy_seed_with(tmp_path, file_name: str, content: str) -> str:
    data_dir = tmp_path / "data"
    shutil.copytree(SEED_DIR, str(data_dir))
    (data_dir / file_name).write_text(content, encoding="utf-8")
    return str(data_dir)


def summary(result: PrerequisiteResult) -> List[Tuple[str, object]]:
    return [(check.code, check.met) for check in result.checks]


# ---------- Grade scale ----------

def test_grade_points_follow_the_four_point_scale() -> None:
    assert grade_points("A") == 4.0
    assert grade_points("b+") == 3.3
    assert grade_points("F") == 0.0


def test_unknown_grade_raises_data_source_error() -> None:
    with pytest.raises(DataSourceError):
        grade_points("Z")


@pytest.mark.parametrize(
    "grade, minimum, expected",
    [("A-", "C", True), ("C", "C", True), ("C-", "C", False), ("D", "D", True), ("F", "D", False)],
)
def test_meets_minimum_compares_grade_points(grade: str, minimum: str, expected: bool) -> None:
    assert meets_minimum(grade, minimum) is expected


# ---------- History ----------

def test_history_returns_only_the_students_records() -> None:
    records = HistoryModel(SEED_DIR).completed_courses(1001)

    assert len(records) == 7
    assert {record.student_id for record in records} == {1001}


def test_student_without_records_has_empty_history() -> None:
    assert HistoryModel(SEED_DIR).completed_courses(1003) == []


def test_invalid_grade_in_history_raises_data_source_error(tmp_path) -> None:
    data_dir = copy_seed_with(
        tmp_path, "completed_courses.csv", "student_id,course_id,term_id,grade\n1001,1,1,Z\n"
    )

    with pytest.raises(DataSourceError):
        HistoryModel(data_dir).completed_courses(1001)


# ---------- Prerequisite verification ----------

def test_all_prerequisites_met_is_satisfied(service: PrerequisiteService) -> None:
    # AC-02.1: CSAI201 needs CSAI102 (C); student 1001 has A-.
    result = service.check(1001, "CSAI201")

    assert result.status == SATISFIED
    assert summary(result) == [("CSAI102", True)]
    assert result.unmet == ()


def test_one_missing_prerequisite_is_not_satisfied(service: PrerequisiteService) -> None:
    # AC-02.2: CSAI202 needs CSAI201 (not taken) and MATH101 (A).
    result = service.check(1001, "CSAI202")

    assert result.status == NOT_SATISFIED
    assert summary(result) == [("CSAI201", False), ("MATH101", True)]
    assert [check.code for check in result.unmet] == ["CSAI201"]


def test_grade_below_minimum_is_not_satisfied(service: PrerequisiteService) -> None:
    # CSAI102 needs CSAI101 (C); student 1002 has D.
    result = service.check(1002, "CSAI102")

    assert result.status == NOT_SATISFIED
    assert result.checks[0].best_grade == "D"


def test_course_without_prerequisites_is_satisfied(service: PrerequisiteService) -> None:
    # AC-02.3, also for a student with no history.
    for student_id in (1001, 1003):
        result = service.check(student_id, "MATH101")

        assert result.status == SATISFIED
        assert result.checks == ()


def test_student_without_history_cannot_be_determined(service: PrerequisiteService) -> None:
    # AC-02.4: never "satisfied" or "not satisfied" without a history.
    result = service.check(1003, "CSAI201")

    assert result.status == CANNOT_DETERMINE
    assert result.notice


def test_course_code_is_matched_case_insensitively(service: PrerequisiteService) -> None:
    assert service.check(1001, " csai201 ").status == SATISFIED


def test_unknown_course_returns_none(service: PrerequisiteService) -> None:
    assert service.check(1001, "BIO999") is None


def test_unrecorded_minimum_grade_cannot_be_determined(tmp_path) -> None:
    # AC-02.4: an incomplete rule is never treated as met or unmet.
    data_dir = copy_seed_with(
        tmp_path, "prerequisites.csv", "course_id,prerequisite_course_id,min_grade\n5,4,\n"
    )

    result = PrerequisiteService(data_dir).check(1001, "CSAI201")

    assert result.status == CANNOT_DETERMINE
    assert summary(result) == [("CSAI102", None)]


def test_prerequisite_missing_from_catalog_cannot_be_determined(tmp_path) -> None:
    data_dir = copy_seed_with(
        tmp_path, "prerequisites.csv", "course_id,prerequisite_course_id,min_grade\n5,77,C\n"
    )

    result = PrerequisiteService(data_dir).check(1001, "CSAI201")

    assert result.status == CANNOT_DETERMINE
    assert result.checks[0].met is None


def test_known_unmet_prerequisite_wins_over_unknown_one(tmp_path) -> None:
    # With "all of" rules, one certain unmet prerequisite already means not satisfied.
    data_dir = copy_seed_with(
        tmp_path,
        "prerequisites.csv",
        "course_id,prerequisite_course_id,min_grade\n6,5,C\n6,1,\n",
    )

    result = PrerequisiteService(data_dir).check(1001, "CSAI202")

    assert result.status == NOT_SATISFIED
    assert summary(result) == [("CSAI201", False), ("MATH101", None)]


def test_minimum_grade_not_on_the_scale_cannot_be_determined(tmp_path) -> None:
    # An unusable rule is unknown; the known unmet prerequisite still decides the result.
    data_dir = copy_seed_with(
        tmp_path,
        "prerequisites.csv",
        "course_id,prerequisite_course_id,min_grade\n6,5,C\n6,1,Pass\n",
    )

    result = PrerequisiteService(data_dir).check(1001, "CSAI202")

    assert result.status == NOT_SATISFIED
    assert summary(result) == [("CSAI201", False), ("MATH101", None)]


def test_conflicting_duplicate_rules_cannot_be_determined(tmp_path) -> None:
    data_dir = copy_seed_with(
        tmp_path,
        "prerequisites.csv",
        "course_id,prerequisite_course_id,min_grade\n5,4,C\n5,4,A\n",
    )

    result = PrerequisiteService(data_dir).check(1001, "CSAI201")

    assert result.status == CANNOT_DETERMINE
    assert result.checks[0].min_grade is None


def test_empty_course_code_returns_none(service: PrerequisiteService) -> None:
    assert service.check(1001, "") is None


def test_lowercase_grades_in_history_are_accepted(tmp_path) -> None:
    data_dir = copy_seed_with(
        tmp_path, "completed_courses.csv", "student_id,course_id,term_id,grade\n1001,4,2,a-\n"
    )

    assert PrerequisiteService(data_dir).check(1001, "CSAI201").status == SATISFIED


def test_best_grade_counts_when_a_course_was_repeated(tmp_path) -> None:
    data_dir = copy_seed_with(
        tmp_path,
        "completed_courses.csv",
        "student_id,course_id,term_id,grade\n1002,3,1,D\n1002,3,2,B\n",
    )

    result = PrerequisiteService(data_dir).check(1002, "CSAI102")

    assert result.status == SATISFIED
    assert result.checks[0].best_grade == "B"


def test_missing_history_file_raises_data_source_error(tmp_path) -> None:
    # AC-02.6: a data failure gives an error, not a result.
    data_dir = tmp_path / "data"
    shutil.copytree(SEED_DIR, str(data_dir))
    os.remove(str(data_dir / "completed_courses.csv"))

    with pytest.raises(DataSourceError):
        PrerequisiteService(str(data_dir)).check(1001, "CSAI201")
