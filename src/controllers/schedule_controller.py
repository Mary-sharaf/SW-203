"""Controller & Flask blueprint for semester schedule creation, plan updates, and conflicts."""

import logging
from typing import Any, Callable, Dict, List, Optional, Tuple

from flask import Blueprint, current_app, render_template, request, session

from controllers.current_student import current_student_id
from models.conflict_detector import ConflictDetector, ConflictReport, SectionSlot
from models.course_model import CourseModel, SectionDetails, Term
from models.csv_store import DataSourceError
from models.schedule_model import DraftSchedule, PlanUpdateResult, ScheduleSection

logger = logging.getLogger(__name__)

schedule_bp = Blueprint("schedule", __name__)


def section_details_to_schedule_section(
    details: SectionDetails, term_id: int
) -> ScheduleSection:
    return ScheduleSection(
        section_id=details.section.section_id,
        section_number=details.section.section_number,
        course_id=details.course_id,
        course_code=details.code,
        course_name=details.name,
        term_id=term_id,
        credit_hours=details.credit_hours,
        status=details.section.status,
        max_capacity=details.section.max_capacity,
        enrolled_count=details.section.enrolled_count,
        meetings=details.section.meetings,
    )


class ScheduleController:
    """Coordinates creating a semester schedule, updating plan selections, and conflict checks."""

    def __init__(
        self,
        data_dir: Optional[str] = None,
        course_model: Optional[CourseModel] = None,
        conflict_detector: Optional[ConflictDetector] = None,
        prerequisite_check: Optional[Callable[[ScheduleSection], Tuple[bool, Optional[str]]]] = None,
    ) -> None:
        self._data_dir = data_dir
        self._course_model = course_model or (CourseModel(data_dir) if data_dir else None)
        self._conflict_detector = conflict_detector or ConflictDetector()
        self._prerequisite_check = prerequisite_check
        self._schedules: Dict[str, DraftSchedule] = {}
        self._custom_sections: Dict[int, ScheduleSection] = {}

    def register_section(self, section: ScheduleSection) -> None:
        self._custom_sections[section.section_id] = section

    def create_schedule(
        self, schedule_id: str, term_id: int, name: str = "Proposed Schedule"
    ) -> DraftSchedule:
        if not schedule_id or not schedule_id.strip():
            raise ValueError("Schedule identifier is required.")
        if term_id <= 0:
            raise ValueError("Valid term_id is required.")

        draft = DraftSchedule(
            term_id=term_id,
            name=name.strip() or "Proposed Schedule",
            conflict_detector=self._conflict_detector,
            prerequisite_check=self._prerequisite_check,
        )
        self._schedules[schedule_id] = draft
        return draft

    def get_schedule(self, schedule_id: str) -> DraftSchedule:
        if schedule_id not in self._schedules:
            raise KeyError(f"Schedule '{schedule_id}' does not exist.")
        return self._schedules[schedule_id]

    def get_or_create_schedule(self, schedule_id: str, term_id: int) -> DraftSchedule:
        existing = self._schedules.get(schedule_id)
        if existing is None or existing.term_id != term_id:
            return self.create_schedule(schedule_id=schedule_id, term_id=term_id)
        return existing

    def _lookup_section(self, section_id: int, term_id: int) -> Optional[ScheduleSection]:
        if section_id in self._custom_sections:
            return self._custom_sections[section_id]
        if self._course_model is None:
            return None
        details = self._course_model.get_section_details(section_id)
        if details is None:
            return None
        return section_details_to_schedule_section(details, term_id=term_id)

    def update_proposed_plan(
        self,
        schedule_id: str,
        action: str,
        section_id: int,
        section: Optional[ScheduleSection] = None,
    ) -> PlanUpdateResult:
        draft = self.get_schedule(schedule_id)
        op = (action or "").strip().lower()

        if op == "add":
            target = section
            if target is None:
                try:
                    target = self._lookup_section(section_id, term_id=draft.term_id)
                except DataSourceError as exc:
                    return PlanUpdateResult(
                        ok=False,
                        action="add",
                        message=f"Data error while retrieving section {section_id}: {exc}",
                        sections=draft.sections,
                        summary=draft.evaluate(),
                    )
            if target is None:
                return PlanUpdateResult(
                    ok=False,
                    action="add",
                    message=f"Section {section_id} was not found.",
                    sections=draft.sections,
                    summary=draft.evaluate(),
                )
            return draft.add_section(target)

        if op == "remove":
            return draft.remove_section(section_id)

        return PlanUpdateResult(
            ok=False,
            action=op,
            message=f"Unknown action '{action}'. Expected 'add' or 'remove'.",
            sections=draft.sections,
            summary=draft.evaluate(),
        )

    def detect_schedule_conflicts(self, schedule_id: str) -> ConflictReport:
        draft = self.get_schedule(schedule_id)
        slots = [
            SectionSlot(
                section_id=sec.section_id,
                section_number=sec.section_number,
                course_code=sec.course_code,
                meetings=sec.meetings,
            )
            for sec in draft.sections
        ]
        return self._conflict_detector.detect_conflicts(slots)


def _session_schedule_key(student_id: int, term_id: int) -> str:
    return f"student-{student_id}-term-{term_id}"


def _sync_session_section_ids(schedule_key: str, draft: DraftSchedule) -> None:
    store: Dict[str, List[int]] = session.setdefault("draft_schedules", {})
    store[schedule_key] = [sec.section_id for sec in draft.sections]
    session.modified = True


def _build_controller_from_app() -> ScheduleController:
    data_dir = current_app.config["DATA_DIR"]
    course_model = CourseModel(data_dir)
    ctrl = ScheduleController(data_dir=data_dir, course_model=course_model)
    student_id = current_student_id()
    if student_id is not None:
        saved_map: Dict[str, List[int]] = session.get("draft_schedules", {})
        prefix = f"student-{student_id}-term-"
        for key, sec_ids in saved_map.items():
            if not key.startswith(prefix):
                continue
            raw_term = key[len(prefix):]
            if not raw_term.isdigit():
                continue
            term_id = int(raw_term)
            draft = ctrl.create_schedule(schedule_id=key, term_id=term_id)
            valid_ids: List[int] = []
            for sid in sec_ids:
                details = course_model.get_section_details(sid)
                if details is not None:
                    res = draft.add_section(section_details_to_schedule_section(details, term_id=term_id))
                    if res.ok:
                        valid_ids.append(sid)
            if valid_ids != sec_ids:
                saved_map[key] = valid_ids
                session["draft_schedules"] = saved_map
                session.modified = True
    return ctrl


def _parse_positive_int(raw_val: str) -> Optional[int]:
    if not (raw_val.isascii() and raw_val.isdigit()):
        return None
    val = int(raw_val)
    return val if val > 0 else None


@schedule_bp.route("/schedule", methods=["GET"])
def builder() -> Tuple[str, int]:
    student_id = current_student_id()
    if student_id is None:
        return _render_builder([], sign_in_required=True, status=401)

    data_dir = current_app.config["DATA_DIR"]
    raw_term = request.args.get("term_id", "").strip()

    try:
        course_model = CourseModel(data_dir)
        terms = course_model.list_terms()
        if not raw_term:
            return _render_builder(terms, message=("info", "Select a semester to build a schedule."))

        term_id = _parse_positive_int(raw_term)
        selected_term: Optional[Term] = next((t for t in terms if t.term_id == term_id), None)
        if term_id is None or selected_term is None:
            return _render_builder(terms, message=("error", "Select a valid semester."), status=400)

        ctrl = _build_controller_from_app()
        key = _session_schedule_key(student_id, term_id)
        draft = ctrl.get_or_create_schedule(schedule_id=key, term_id=term_id)
        summary = draft.evaluate()
        offerings = course_model.get_offerings(term_id)
    except DataSourceError:
        logger.exception("Schedule builder could not load data")
        return _render_builder([], load_failed=True, status=500)

    return _render_builder(
        terms,
        selected_term=selected_term,
        offerings=offerings,
        sections=list(draft.sections),
        summary=summary,
    )


@schedule_bp.route("/schedule/update", methods=["POST"])
def update_plan() -> Tuple[str, int]:
    student_id = current_student_id()
    if student_id is None:
        return _render_builder([], sign_in_required=True, status=401)

    data_dir = current_app.config["DATA_DIR"]
    action = request.form.get("action", "").strip().lower()
    raw_term = request.form.get("term_id", "").strip()
    raw_section = request.form.get("section_id", "").strip()

    try:
        course_model = CourseModel(data_dir)
        terms = course_model.list_terms()
        term_id = _parse_positive_int(raw_term)
        section_id = _parse_positive_int(raw_section)
        selected_term = next((t for t in terms if t.term_id == term_id), None)

        if term_id is None or selected_term is None or section_id is None:
            return _render_builder(
                terms,
                selected_term=selected_term,
                message=("error", "Valid semester and section identifiers are required."),
                status=400,
            )

        ctrl = _build_controller_from_app()
        key = _session_schedule_key(student_id, term_id)
        draft = ctrl.get_or_create_schedule(schedule_id=key, term_id=term_id)
        result = ctrl.update_proposed_plan(schedule_id=key, action=action, section_id=section_id)
        _sync_session_section_ids(key, draft)
        offerings = course_model.get_offerings(term_id)
    except DataSourceError:
        logger.exception("Schedule update failed due to data error")
        return _render_builder([], load_failed=True, status=500)

    level = "info" if result.ok else "error"
    status_code = 200 if result.ok else 400
    return _render_builder(
        terms,
        selected_term=selected_term,
        offerings=offerings,
        sections=list(result.sections),
        summary=result.summary,
        message=(level, result.message),
        status=status_code,
    )


def _render_builder(terms: List[Term], status: int = 200, **context: Any) -> Tuple[str, int]:
    page = render_template(
        "schedule/builder.html",
        terms=terms,
        selected_term=context.get("selected_term"),
        offerings=context.get("offerings", []),
        sections=context.get("sections", []),
        summary=context.get("summary"),
        message=context.get("message"),
        sign_in_required=context.get("sign_in_required", False),
        load_failed=context.get("load_failed", False),
        retry_url=request.full_path,
    )
    return page, status
"""Export Schedule Plan as PDF (FR-14, UC-14).

Pages:
- /schedule/export      shows the chosen sections and the "Download PDF" button
- /schedule/export/pdf  sends the PDF file

The chosen sections come in the address, for example /schedule/export?section=101&section=108.
"""
import logging
from datetime import datetime

from flask import Blueprint, Response, current_app, render_template, request

from controllers.auth import get_signed_in_user, permission_required
from models.course_model import CourseModel
from models.csv_store import DataSourceError
from models.schedule_export_model import ScheduleExportError, ScheduleExportModel, make_schedule_pdf

logger = logging.getLogger(__name__)

schedule_bp = Blueprint("schedule", __name__, url_prefix="/schedule")


@schedule_bp.route("/export")
@permission_required("schedule", "export")
def show_export_page():
    data_dir = current_app.config["DATA_DIR"]
    section_ids = get_chosen_section_ids()

    try:
        rows = ScheduleExportModel(data_dir).get_schedule_rows(section_ids)
        offerings = get_active_term_offerings(data_dir)
    except ScheduleExportError as error:
        return show_error(str(error), 400)
    except DataSourceError:
        logger.exception("Could not load the schedule")
        page = render_template("schedule/export.html", load_failed=True, retry_url=request.full_path)
        return page, 500

    total_credits = 0
    for row in rows:
        total_credits = total_credits + row.credit_hours

    return render_template(
        "schedule/export.html",
        rows=rows,
        total_credits=total_credits,
        offerings=offerings,
        chosen=section_ids,
        query=request.query_string.decode(),
    )


@schedule_bp.route("/export/pdf")
@permission_required("schedule", "export")
def download_schedule_pdf():
    student = get_signed_in_user()
    section_ids = get_chosen_section_ids()

    if len(section_ids) == 0:
        return show_error("Your schedule is empty. Add at least one section before exporting.", 400)

    try:
        rows = ScheduleExportModel(current_app.config["DATA_DIR"]).get_schedule_rows(section_ids)
        pdf_bytes = make_schedule_pdf(student.full_name, rows, datetime.now())
    except ScheduleExportError as error:
        return show_error(str(error), 400)
    except Exception:
        # Any other problem while making the file: show a message, never a broken file.
        logger.exception("Could not create the schedule PDF")
        return show_error("The PDF could not be created. Please try again.", 500)

    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": "attachment; filename=schedule-plan.pdf"},
    )


# ================= helpers =================


def get_chosen_section_ids():
    """The section ids in the address, without repeats. Values that are not numbers are ignored."""
    section_ids = []
    for value in request.args.getlist("section"):
        if value.isdigit() and int(value) not in section_ids:
            section_ids.append(int(value))
    return section_ids


def get_active_term_offerings(data_dir: str):
    """Course offerings of the ACTIVE term, shown in the section picker."""
    course_model = CourseModel(data_dir)
    for term in course_model.list_terms():
        if term.status == "ACTIVE":
            return course_model.get_offerings(term.term_id)
    return []


def show_error(message: str, status: int):
    page = render_template("schedule/export.html", error=message, rows=[], offerings=[], chosen=[])
    return page, status
