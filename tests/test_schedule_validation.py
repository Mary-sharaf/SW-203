"""Tests for the validation summary (FR-10, UC-10, AC-10.1 to AC-10.4) and NFR-05."""
import os
import shutil
import time

import pytest

from models.csv_store import DataSourceError
from models.schedule_validation_service import (
    FULL_SECTION,
    HAS_WARNINGS,
    INCOMPLETE_DATA,
    NO_ISSUES,
    NO_SECTIONS,
    NOT_OFFERED,
    PREREQUISITE,
    TIME_CONFLICT,
    ScheduleValidationService,
)

SEED_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "data")


@pytest.fixture
def data_dir(tmp_path) -> str:
    target = tmp_path / "data"
    shutil.copytree(SEED_DIR, target, ignore=shutil.ignore_patterns("audit_logs.csv"))
    return str(target)


def validate(data_dir: str, section_ids, student_id: int = 1001):
    return ScheduleValidationService(data_dir).validate(student_id, section_ids)


def kinds(summary):
    return {issue.kind for issue in summary.issues}


def test_clean_plan_has_no_issues(data_dir: str) -> None:  # AC-10.1
    # CSAI201 (101), CSAI102 (108), MATH102 (104): no overlap, open, capacity recorded.
    summary = validate(data_dir, [101, 108, 104])
    assert summary.status == NO_ISSUES and summary.issues == ()


def test_empty_plan_is_not_reported_as_clean(data_dir: str) -> None:
    summary = validate(data_dir, [])
    assert summary.status == NO_SECTIONS and summary.is_empty and summary.total_credits == 0


def test_time_conflict_gives_a_warning_for_both_sections(data_dir: str) -> None:  # AC-10.2
    summary = validate(data_dir, [101, 103])
    assert summary.status == HAS_WARNINGS
    conflicts = summary.issues_of_kind(TIME_CONFLICT)
    assert sorted(issue.section_id for issue in conflicts) == [101, 103]
    assert all("SUN 10:00-10:30" in issue.message for issue in conflicts)


def test_back_to_back_sections_have_no_conflict(data_dir: str) -> None:
    # Section 101 ends TUE 10:30 and 108 starts TUE 10:30 (seed test case).
    assert TIME_CONFLICT not in kinds(validate(data_dir, [101, 108]))


def test_full_section_gives_a_warning(data_dir: str) -> None:  # AC-10.2
    summary = validate(data_dir, [102])
    assert [issue.section_id for issue in summary.issues_of_kind(FULL_SECTION)] == [102]
    assert summary.status == HAS_WARNINGS


def test_unmet_prerequisite_names_the_missing_course(data_dir: str) -> None:  # AC-10.2
    # Student 1002 has CSAI101 with grade D; CSAI102 (section 108) needs a C.
    summary = validate(data_dir, [108], student_id=1002)
    message = summary.issues_of_kind(PREREQUISITE)[0].message
    assert "CSAI102" in message and "CSAI101" in message and "not satisfied" in message


def test_undetermined_prerequisite_is_a_warning(data_dir: str) -> None:
    summary = validate(data_dir, [108], student_id=1003)  # no history recorded
    assert "cannot be determined" in summary.issues_of_kind(PREREQUISITE)[0].message
    assert summary.status == HAS_WARNINGS


def test_unrecorded_capacity_is_incomplete_data_never_clean(data_dir: str) -> None:
    summary = validate(data_dir, [105])  # capacity not recorded
    assert any("capacity not recorded" in issue.message for issue in summary.issues_of_kind(INCOMPLETE_DATA))
    assert summary.status == HAS_WARNINGS and summary.has_incomplete_data


def test_unrecorded_meeting_time_is_incomplete_data(data_dir: str) -> None:
    summary = validate(data_dir, [106])
    assert any("incomplete check" in issue.message for issue in summary.issues_of_kind(INCOMPLETE_DATA))
    assert summary.conflict_report.incomplete[0].section_id == 106


def test_cancelled_and_unknown_sections_are_no_longer_offered(data_dir: str) -> None:
    summary = validate(data_dir, [107, 999])
    assert sorted(issue.section_id for issue in summary.issues_of_kind(NOT_OFFERED)) == [107, 999]
    assert summary.status == HAS_WARNINGS


def test_removing_the_only_issue_refreshes_the_status(data_dir: str) -> None:  # AC-10.3
    assert validate(data_dir, [101, 103, 108, 104]).status == HAS_WARNINGS
    assert validate(data_dir, [101, 108, 104]).status == NO_ISSUES


def test_credit_total_counts_each_course_once(data_dir: str) -> None:
    # 101 and 102 are two sections of CSAI201 (3 credits); 106 is ENGL101 (2 credits).
    assert validate(data_dir, [101, 102, 106]).total_credits == 5


def test_validation_changes_no_stored_data(data_dir: str) -> None:  # GR-3
    before = {name: open(os.path.join(data_dir, name), "rb").read() for name in os.listdir(data_dir)}
    validate(data_dir, [101, 103, 102, 105, 106, 107, 999])
    after = {name: open(os.path.join(data_dir, name), "rb").read() for name in os.listdir(data_dir)}
    assert before == after


def test_unreadable_data_raises_instead_of_returning_a_result(data_dir: str) -> None:
    os.remove(os.path.join(data_dir, "meeting_times.csv"))
    with pytest.raises(DataSourceError):
        validate(data_dir, [101])


def test_validation_is_fast_enough(data_dir: str) -> None:
    """NFR-05: 95 of 100 validations return within 2.0 seconds."""
    durations = []
    for _ in range(100):
        start = time.perf_counter()
        validate(data_dir, [101, 103, 104, 105, 106, 108, 109])
        durations.append(time.perf_counter() - start)
    assert sorted(durations)[94] < 2.0
