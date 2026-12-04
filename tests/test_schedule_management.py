"""Tests for save, load and clear of the proposed schedule and the validation page.

FR-09 Review Conflict Results, FR-10 Review Validation Summary, FR-11 Save Proposed Schedule,
FR-12 Load Saved Schedule, FR-13 Clear Schedule Plan.
"""
import os
import shutil
from datetime import datetime

import pytest
from flask import Flask
from flask.testing import FlaskClient

import controllers.schedule_management_controller as controller
import models.schedule_repository as repository_module
from app import create_app
from models.csv_store import DataSourceError
from models.schedule_repository import ScheduleRepository
from models.schedule_service import ScheduleSaveError, ScheduleService

SEED_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "data")
FIXED_TIME = datetime(2026, 12, 4, 14, 5, 30)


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
def student(app: Flask, monkeypatch) -> FlaskClient:
    monkeypatch.setattr(controller, "get_server_time", lambda: FIXED_TIME)
    return signed_in(app, "student1001@planner.test", "Student-1001")


def text(response) -> str:
    return response.data.decode()


def row(course: str) -> str:
    """How a course appears in the workspace table (the section picker uses a label instead)."""
    return "<td>" + course + "</td>"


def choose(client: FlaskClient, *section_ids: int, term_id: int = 3):
    return client.post("/schedule/workspace", data={"term_id": str(term_id), "section": [str(i) for i in section_ids]})


def save(client: FlaskClient, term_id: int = 3):
    return client.post("/schedule/save", data={"term_id": str(term_id)})


def snapshot(data_dir: str, *skip: str) -> dict:
    return {
        name: open(os.path.join(data_dir, name), "rb").read()
        for name in sorted(os.listdir(data_dir))
        if name not in skip
    }


# ----- access (FR-19 rules apply to every action) -----


@pytest.mark.parametrize(
    "method, url",
    [("get", "/schedule/manage"), ("post", "/schedule/save"), ("post", "/schedule/load"),
     ("post", "/schedule/clear"), ("post", "/schedule/workspace")],
)
def test_pages_need_sign_in(app: Flask, method: str, url: str) -> None:
    assert getattr(app.test_client(), method)(url).status_code == 401


@pytest.mark.parametrize("url", ["/schedule/save", "/schedule/load", "/schedule/clear"])
def test_actions_are_denied_to_non_students(app: Flask, url: str) -> None:
    admin = signed_in(app, "admin9001@planner.test", "Admin-9001")
    assert admin.post(url, data={"term_id": "3"}).status_code == 403
    assert admin.get("/schedule/manage").status_code == 403


# ----- FR-10 validation summary and FR-09 conflict results on the page -----


def test_empty_workspace_page(student: FlaskClient) -> None:
    page = text(student.get("/schedule/manage"))
    assert "Your workspace is empty" in page and "Nothing to validate" in page
    assert "Fall 2026" in page and "No schedule has been saved" in page


def test_page_shows_status_and_warnings_for_a_conflicting_plan(student: FlaskClient) -> None:
    page = text(choose(student, 101, 103))
    assert "Has warnings" in page and "Time conflict" in page
    assert "SUN" in page and "10:00-10:30" in page  # FR-09: day and overlap interval
    assert "No issues detected" not in page


def test_page_shows_no_issues_for_a_clean_plan(student: FlaskClient) -> None:
    page = text(choose(student, 101, 108, 104))
    assert "No issues detected" in page and "No conflicts detected" in page
    assert "Total credit hours" in page


def test_incomplete_data_is_never_called_conflict_free(student: FlaskClient) -> None:
    page = text(choose(student, 106, 108))  # 106 has no recorded meeting time
    assert "Incomplete check" in page and "Data notice" in page
    assert "No conflicts detected" not in page and "No issues detected" not in page


def test_single_section_is_nothing_to_compare(student: FlaskClient) -> None:
    assert "Nothing to compare" in text(choose(student, 101))


def test_planning_notice_is_visible(student: FlaskClient) -> None:
    assert "planning artifacts, not official registrations" in text(student.get("/schedule/manage"))


def test_unknown_term_is_rejected(student: FlaskClient) -> None:
    response = student.get("/schedule/manage?term_id=99")
    assert response.status_code == 400 and "Select a valid term" in text(response)


def test_data_failure_shows_error_and_no_results(student: FlaskClient, data_dir: str) -> None:
    choose(student, 101)
    os.remove(os.path.join(data_dir, "meeting_times.csv"))
    response = student.get("/schedule/manage")
    assert response.status_code == 500
    page = text(response)
    assert "could not be loaded" in page and "Retry" in page
    assert "Validation summary" not in page and "No issues detected" not in page


# ----- FR-11 save -----


def test_save_empty_workspace_is_refused(student: FlaskClient, data_dir: str) -> None:
    response = save(student)
    assert response.status_code == 400 and "workspace is empty" in text(response)
    assert not os.path.exists(os.path.join(data_dir, "draft_schedules.csv"))


def test_save_stores_the_sections_and_confirms_with_time(student: FlaskClient, data_dir: str) -> None:
    choose(student, 101, 108, 104)
    response = save(student)

    assert response.status_code == 200
    assert "Schedule saved for Fall 2026 on 2026-12-04 14:05." in text(response)
    saved = ScheduleService(data_dir).load(1001, 3)
    assert saved.section_ids == (101, 104, 108) and saved.updated_at == "2026-12-04 14:05:30"


def test_plan_with_warnings_can_be_saved(student: FlaskClient, data_dir: str) -> None:
    choose(student, 101, 103)
    assert "Schedule saved" in text(save(student))
    assert ScheduleService(data_dir).load(1001, 3).section_ids == (101, 103)


def test_saving_again_replaces_the_saved_schedule(student: FlaskClient, data_dir: str) -> None:
    choose(student, 101, 108)
    save(student)
    choose(student, 104)
    save(student)

    assert ScheduleService(data_dir).load(1001, 3).section_ids == (104,)
    with open(os.path.join(data_dir, "draft_schedules.csv")) as handle:
        assert len(handle.read().strip().splitlines()) == 2  # header + exactly one schedule


def test_each_student_and_term_has_its_own_saved_schedule(app: Flask, data_dir: str, monkeypatch) -> None:
    monkeypatch.setattr(controller, "get_server_time", lambda: FIXED_TIME)
    first = signed_in(app, "student1001@planner.test", "Student-1001")
    second = signed_in(app, "student1002@planner.test", "Student-1002")
    choose(first, 101)
    save(first)
    choose(second, 108)
    save(second)
    choose(first, 201, term_id=4)
    save(first, term_id=4)

    service = ScheduleService(data_dir)
    assert service.load(1001, 3).section_ids == (101,)
    assert service.load(1002, 3).section_ids == (108,)
    assert service.load(1001, 4).section_ids == (201,)


def test_save_refuses_a_section_of_another_term(student: FlaskClient, data_dir: str) -> None:
    choose(student, 101, 201)  # 201 is offered in Spring 2027
    response = save(student)
    assert response.status_code == 400 and "not offered in Fall 2026" in text(response)
    assert ScheduleService(data_dir).load(1001, 3) is None


def test_save_refuses_an_unknown_section(student: FlaskClient) -> None:
    choose(student, 101, 999)
    response = save(student)
    assert response.status_code == 400 and "Section 999 does not exist" in text(response)


def test_save_without_a_valid_term_is_refused(student: FlaskClient) -> None:
    response = student.post("/schedule/save", data={"term_id": "abc"})
    assert response.status_code == 400 and "Select a valid term" in text(response)


def test_save_changes_no_catalog_or_history_data(student: FlaskClient, data_dir: str) -> None:  # GR-3
    before = snapshot(data_dir)
    choose(student, 101, 108)
    save(student)
    after = snapshot(data_dir, "draft_schedules.csv", "draft_schedule_items.csv")
    assert after == before


def test_failed_save_shows_error_and_keeps_the_old_schedule(
    student: FlaskClient, data_dir: str, monkeypatch
) -> None:
    choose(student, 101, 108)
    save(student)
    before = snapshot(data_dir)

    real_write = repository_module.write_rows

    def fail_on_schedule_row(directory, file_name, fieldnames, rows):
        if file_name == repository_module.DRAFTS_FILE:
            raise DataSourceError("disk full")
        real_write(directory, file_name, fieldnames, rows)

    monkeypatch.setattr(repository_module, "write_rows", fail_on_schedule_row)
    choose(student, 104)
    response = save(student)

    assert response.status_code == 500
    page = text(response)
    assert "could not be saved" in page and "Schedule saved for" not in page
    assert snapshot(data_dir) == before  # items were put back, schedule unchanged


def test_failed_first_write_shows_error(student: FlaskClient, data_dir: str, monkeypatch) -> None:
    def always_fail(*args):
        raise DataSourceError("read-only disk")

    monkeypatch.setattr(repository_module, "write_rows", always_fail)
    choose(student, 101)
    response = save(student)
    assert response.status_code == 500 and "Schedule saved for" not in text(response)


# ----- FR-12 load -----


def test_load_puts_the_saved_schedule_into_the_workspace(student: FlaskClient) -> None:
    choose(student, 101, 108, 104)
    save(student)
    student.post("/schedule/clear", data={"term_id": "3", "confirm": "yes"})

    response = student.post("/schedule/load", data={"term_id": "3"})
    page = text(response)
    assert response.status_code == 200 and "Loaded the schedule saved on 2026-12-04 14:05" in page
    assert row("CSAI201 - Data Structures") in page and row("MATH102 - Calculus II") in page
    assert "No issues detected" in page


def test_load_without_a_saved_schedule_shows_an_empty_workspace(student: FlaskClient) -> None:
    choose(student, 101)
    page = text(student.post("/schedule/load", data={"term_id": "3"}))
    assert "No saved schedule for Fall 2026" in page and "Your workspace is empty" in page


def test_load_runs_the_checks_again_and_warns_about_a_removed_section(
    student: FlaskClient, data_dir: str
) -> None:
    choose(student, 101, 108)
    save(student)
    path = os.path.join(data_dir, "sections.csv")
    with open(path, encoding="utf-8") as handle:
        content = handle.read()
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content.replace("108,4,3,1,45,30,OPEN", "108,4,3,1,45,30,CANCELLED"))

    page = text(student.post("/schedule/load", data={"term_id": "3"}))
    assert "No longer offered" in page and "CSAI102 section 1 (ID 108) is no longer offered" in page
    assert "Has warnings" in page


def test_load_failure_is_an_error_and_the_workspace_stays(student: FlaskClient, data_dir: str) -> None:
    choose(student, 101, 108)
    save(student)
    choose(student, 104)
    with open(os.path.join(data_dir, "draft_schedule_items.csv"), "w", encoding="utf-8") as handle:
        handle.write("wrong,header\n1,2\n")

    response = student.post("/schedule/load", data={"term_id": "3"})
    assert response.status_code == 500 and "Loaded the schedule" not in text(response)


def test_a_student_never_loads_another_students_schedule(app: Flask, monkeypatch) -> None:
    monkeypatch.setattr(controller, "get_server_time", lambda: FIXED_TIME)
    first = signed_in(app, "student1001@planner.test", "Student-1001")
    other = signed_in(app, "student1002@planner.test", "Student-1002")
    choose(first, 101)
    save(first)

    page = text(other.post("/schedule/load", data={"term_id": "3"}))
    assert "No saved schedule for Fall 2026" in page and row("CSAI201 - Data Structures") not in page


# ----- FR-13 clear -----


def test_clear_asks_for_confirmation_first(student: FlaskClient) -> None:
    choose(student, 101, 108)
    response = student.post("/schedule/clear", data={"term_id": "3"})
    assert response.status_code == 200
    assert "Yes, clear the workspace" in text(response) and "Cancel" in text(response)
    assert row("CSAI201 - Data Structures") in text(student.get("/schedule/manage"))  # nothing cleared yet


def test_confirmed_clear_empties_the_workspace_and_resets_the_total(student: FlaskClient) -> None:
    choose(student, 101, 108)
    page = text(student.post("/schedule/clear", data={"term_id": "3", "confirm": "yes"}))
    assert "workspace was cleared" in page and "Your workspace is empty" in page
    assert "Total credit hours" not in page  # empty grid, total back to zero


def test_cancelled_clear_leaves_the_workspace_unchanged(student: FlaskClient) -> None:
    choose(student, 101, 108)
    student.post("/schedule/clear", data={"term_id": "3"})
    cancel_target = student.get("/schedule/manage?term_id=3")  # what the Cancel link opens
    assert row("CSAI201 - Data Structures") in text(cancel_target)
    assert row("CSAI102 - Object-Oriented Programming") in text(cancel_target)


def test_clear_never_deletes_the_saved_schedule(student: FlaskClient, data_dir: str) -> None:
    choose(student, 101, 108)
    save(student)
    student.post("/schedule/clear", data={"term_id": "3", "confirm": "yes"})
    assert ScheduleService(data_dir).load(1001, 3).section_ids == (101, 108)


def test_clear_on_an_empty_workspace_is_refused(student: FlaskClient) -> None:
    response = student.post("/schedule/clear", data={"term_id": "3", "confirm": "yes"})
    assert response.status_code == 400 and "nothing to clear" in text(response)


def test_clear_only_affects_the_chosen_term(student: FlaskClient) -> None:
    choose(student, 101, term_id=3)
    choose(student, 201, term_id=4)
    student.post("/schedule/clear", data={"term_id": "3", "confirm": "yes"})
    assert row("CSAI202 - Algorithms") in text(student.get("/schedule/manage?term_id=4"))
    assert row("CSAI201 - Data Structures") not in text(student.get("/schedule/manage?term_id=3"))


# ----- repository and service -----


def test_repository_returns_nothing_before_the_first_save(data_dir: str) -> None:
    assert ScheduleRepository(data_dir).find(1001, 3) is None


def test_repository_new_schedules_get_new_ids(data_dir: str) -> None:
    repository = ScheduleRepository(data_dir)
    first = repository.save(1001, 3, [101], FIXED_TIME)
    second = repository.save(1002, 3, [108], FIXED_TIME)
    assert (first.draft_id, second.draft_id) == (1, 2)


def test_repository_keeps_the_first_save_time_when_replacing(data_dir: str) -> None:
    repository = ScheduleRepository(data_dir)
    repository.save(1001, 3, [101], FIXED_TIME)
    replaced = repository.save(1001, 3, [108], datetime(2026, 12, 5, 9, 0, 0))
    assert replaced.created_at == "2026-12-04 14:05:30" and replaced.updated_at == "2026-12-05 09:00:00"


def test_repository_damaged_file_is_a_data_failure(data_dir: str) -> None:
    with open(os.path.join(data_dir, "draft_schedules.csv"), "w", encoding="utf-8") as handle:
        handle.write("draft_id,student_id\n1,1001\n")
    with pytest.raises(DataSourceError):
        ScheduleRepository(data_dir).find(1001, 3)


def test_service_refuses_an_empty_selection(data_dir: str) -> None:
    with pytest.raises(ScheduleSaveError):
        ScheduleService(data_dir).save(1001, 3, [], FIXED_TIME)
