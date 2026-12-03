"""Unit and Flask route tests for schedule creation, conflicts, and plan updates."""

import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from app import create_app
from controllers.schedule_controller import ScheduleController
from models.conflict_detector import ConflictDetector, SectionSlot
from models.course_model import MeetingTime
from models.schedule_model import ScheduleSection


def _section(
    sid: int,
    cid: int,
    code: str,
    term_id: int = 1,
    credits: int | None = 3,
    status: str | None = "OPEN",
    max_cap: int | None = 30,
    enrolled: int | None = 10,
    meetings: tuple[MeetingTime, ...] = (MeetingTime("MON", "09:00", "10:30"),),
) -> ScheduleSection:
    return ScheduleSection(
        section_id=sid,
        section_number=f"0{sid}",
        course_id=cid,
        course_code=code,
        course_name=f"{code} Course",
        term_id=term_id,
        credit_hours=credits,
        status=status,
        max_capacity=max_cap,
        enrolled_count=enrolled,
        meetings=meetings,
    )


def test_conflict_detector_rules():
    detector = ConflictDetector()

    overlap = detector.detect_conflicts([
        SectionSlot(1, "01", "CSAI 203", (MeetingTime("MON", "09:00", "10:30"),)),
        SectionSlot(2, "02", "CSAI 204", (MeetingTime("MON", "10:00", "11:30"),)),
    ])
    assert overlap.status == "CONFLICTS_FOUND"
    assert len(overlap.conflicts) == 1
    assert overlap.conflicts[0].day == "MON"
    assert overlap.conflicts[0].overlap_interval == "10:00-10:30"

    back_to_back = detector.detect_conflicts([
        SectionSlot(1, "01", "CSAI 203", (MeetingTime("MON", "09:00", "10:30"),)),
        SectionSlot(2, "02", "CSAI 204", (MeetingTime("MON", "10:30", "12:00"),)),
    ])
    assert back_to_back.status == "NO_CONFLICTS"

    incomplete = detector.detect_conflicts([
        SectionSlot(1, "01", "CSAI 203", (MeetingTime("MON", "11:00", "10:00"),)),
        SectionSlot(2, "02", "CSAI 204", ()),
    ])
    assert incomplete.status == "INCOMPLETE"
    assert incomplete.incomplete_section_ids == (1, 2)


def test_schedule_add_remove_duplicates_and_term():
    ctrl = ScheduleController()
    ctrl.create_schedule("draft-1", term_id=1)

    s1 = _section(1, 10, "CSAI 203", term_id=1, meetings=(MeetingTime("MON", "09:00", "10:30"),))
    s2 = _section(2, 20, "CSAI 204", term_id=1, meetings=(MeetingTime("MON", "10:00", "11:30"),))
    s3 = _section(3, 30, "MATH 201", term_id=2)

    r1 = ctrl.update_proposed_plan("draft-1", "add", 1, section=s1)
    assert r1.ok is True
    assert r1.summary.status == "No issues detected"

    dup = ctrl.update_proposed_plan("draft-1", "add", 1, section=s1)
    assert dup.ok is False

    wrong_term = ctrl.update_proposed_plan("draft-1", "add", 3, section=s3)
    assert wrong_term.ok is False

    r2 = ctrl.update_proposed_plan("draft-1", "add", 2, section=s2)
    assert r2.ok is True
    assert r2.summary.status == "Has warnings"
    assert any(w.kind == "TIME_CONFLICT" for w in r2.summary.warnings)

    r3 = ctrl.update_proposed_plan("draft-1", "remove", 2)
    assert r3.ok is True
    assert r3.summary.status == "No issues detected"


def test_flask_schedule_routes(tmp_path: Path):
    (tmp_path / "terms.csv").write_text(
        "term_id,name,start_date,end_date,add_drop_deadline,status\n"
        "1,Fall 2026,2026-09-01,2026-12-20,2026-09-15,ACTIVE\n",
        encoding="utf-8",
    )
    (tmp_path / "courses.csv").write_text(
        "course_id,code,name,credit_hours,department_id,description\n"
        "10,CSAI203,Software Engineering,3,1,\n"
        "20,CSAI204,Operating Systems,3,1,\n",
        encoding="utf-8",
    )
    (tmp_path / "sections.csv").write_text(
        "section_id,course_id,term_id,room_id,instructor_id,section_number,delivery_mode,max_capacity,enrolled_count,status\n"
        "1,10,1,,,01,IN PERSON,30,10,OPEN\n"
        "2,20,1,,,01,IN PERSON,30,10,OPEN\n",
        encoding="utf-8",
    )
    (tmp_path / "meeting_times.csv").write_text(
        "meeting_id,section_id,day_of_week,start_time,end_time\n"
        "1,1,MON,09:00,10:30\n"
        "2,2,MON,10:00,11:30\n",
        encoding="utf-8",
    )

    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-secret",
        "DATA_DIR": str(tmp_path),
        "DEMO_STUDENT_ID": 1001,
    })
    client = app.test_client()

    get_resp = client.get("/schedule?term_id=1")
    assert get_resp.status_code == 200
    assert b"Schedule Builder" in get_resp.data

    add1 = client.post("/schedule/update", data={"term_id": "1", "section_id": "1", "action": "add"})
    assert add1.status_code == 200
    assert b"No issues detected" in add1.data

    add2 = client.post("/schedule/update", data={"term_id": "1", "section_id": "2", "action": "add"})
    assert add2.status_code == 200
    assert b"Has warnings" in add2.data
    assert b"10:00-10:30" in add2.data

    rem2 = client.post("/schedule/update", data={"term_id": "1", "section_id": "2", "action": "remove"})
    assert rem2.status_code == 200
    assert b"No issues detected" in rem2.data