"""Schedule management: validation summary, save, load and clear (Member 3).

Page:   /schedule/manage                 workspace, validation summary (FR-10),
                                         conflict results (FR-09), saved-schedule info
Actions (all POST, student only, always for the signed-in student):
        /schedule/save                   FR-11 Save Proposed Schedule
        /schedule/load                   FR-12 Load Saved Schedule
        /schedule/clear                  FR-13 Clear Schedule Plan (asks for confirmation)
        /schedule/workspace              stand-in section picker until the builder (FR-03/FR-07) is merged

Outcomes follow Design Sequence Diagrams 5 and 6: 200 success, 400 invalid request or empty
workspace, 401 not signed in, 403 no permission, 500 data failure. A failed save never shows
a success message and leaves the saved schedule unchanged (GR-1).
"""
import logging
from datetime import datetime
from typing import Any, List, Optional, Tuple

from flask import Blueprint, current_app, render_template, request

from controllers.auth import get_signed_in_user, permission_required
from controllers.workspace import clear_workspace, get_workspace, set_workspace
from models.course_model import CourseModel, Term
from models.csv_store import DataSourceError
from models.schedule_service import ScheduleSaveError, ScheduleService
from models.schedule_validation_service import ISSUE_ORDER, ScheduleValidationService

logger = logging.getLogger(__name__)

schedule_manage_bp = Blueprint("schedule_manage", __name__, url_prefix="/schedule")


def get_server_time() -> datetime:
    """Time stamped on a save. A separate function so tests can set a fixed time."""
    return datetime.now()


@schedule_manage_bp.route("/manage")
@permission_required("schedule", "view")
def show_schedule_page():
    terms, failed = load_terms()
    if failed:
        return render_page([], None, status=500, load_failed=True)
    asked_for_term = request.args.get("term_id", "").strip() != ""
    term, error = pick_term(terms, request.args.get("term_id"))
    if term is None:
        # No term chosen yet is a prompt; a term that does not exist is a bad request.
        return render_page(terms, None, message=error, kind="error" if asked_for_term else "notice",
                           status=400 if asked_for_term else 200)
    return render_page(terms, term)


@schedule_manage_bp.route("/workspace", methods=["POST"])
@permission_required("schedule", "view")
def update_workspace():
    """Stand-in for the schedule builder: replace the workspace with the chosen sections."""
    terms, failed = load_terms()
    if failed:
        return render_page([], None, status=500, load_failed=True)
    term, error = pick_term(terms, request.form.get("term_id"))
    if term is None:
        return render_page(terms, None, message=error, kind="error", status=400)

    section_ids: List[int] = []
    for value in request.form.getlist("section"):
        if value.isdigit() and int(value) not in section_ids:
            section_ids.append(int(value))
    set_workspace(term.term_id, section_ids)
    return render_page(terms, term, message="Workspace updated.", kind="info")


@schedule_manage_bp.route("/save", methods=["POST"])
@permission_required("schedule", "save")
def save_schedule():
    """FR-11: store the workspace as the student's schedule for the term."""
    terms, failed = load_terms()
    if failed:
        return render_page([], None, status=500, load_failed=True)
    term, error = pick_term(terms, request.form.get("term_id"))
    if term is None:
        return render_page(terms, None, message=error, kind="error", status=400)

    student = get_signed_in_user()
    try:
        saved = ScheduleService(data_dir()).save(
            student.user_id, term.term_id, get_workspace(term.term_id), get_server_time()
        )
    except ScheduleSaveError as save_error:
        return render_page(terms, term, message=str(save_error), kind="error", status=400)
    except DataSourceError:
        logger.exception("Could not save the schedule")
        return render_page(
            terms, term, kind="error", status=500,
            message="The schedule could not be saved. Your previously saved schedule is unchanged. Please try again.",
        )

    # Shown only now, after the save really happened (FR-11).
    message = "Schedule saved for " + term.name + " on " + saved.updated_at[:16] + "."
    return render_page(terms, term, message=message, kind="success", saved=saved)


@schedule_manage_bp.route("/load", methods=["POST"])
@permission_required("schedule", "load")
def load_schedule():
    """FR-12: put the saved schedule of the term into the workspace and re-run all checks."""
    terms, failed = load_terms()
    if failed:
        return render_page([], None, status=500, load_failed=True)
    term, error = pick_term(terms, request.form.get("term_id"))
    if term is None:
        return render_page(terms, None, message=error, kind="error", status=400)

    student = get_signed_in_user()
    try:
        saved = ScheduleService(data_dir()).load(student.user_id, term.term_id)
    except DataSourceError:
        logger.exception("Could not load the saved schedule")
        # The schedule is not shown as loaded and the workspace stays as it was.
        return render_page(terms, term, status=500, load_failed=True)

    if saved is None:
        clear_workspace(term.term_id)
        return render_page(
            terms, term, kind="notice",
            message="No saved schedule for " + term.name + ". The workspace is empty.",
        )

    set_workspace(term.term_id, list(saved.section_ids))
    return render_page(
        terms, term, kind="success", saved=saved,
        message="Loaded the schedule saved on " + saved.updated_at[:16] + " for " + term.name
                + ". All checks were run again.",
    )


@schedule_manage_bp.route("/clear", methods=["POST"])
@permission_required("schedule", "clear")
def clear_schedule():
    """FR-13: empty the workspace after confirmation. A saved schedule is never deleted."""
    terms, failed = load_terms()
    if failed:
        return render_page([], None, status=500, load_failed=True)
    term, error = pick_term(terms, request.form.get("term_id"))
    if term is None:
        return render_page(terms, None, message=error, kind="error", status=400)

    section_ids = get_workspace(term.term_id)
    if len(section_ids) == 0:
        return render_page(
            terms, term, kind="notice", status=400,
            message="Your workspace is already empty, so there is nothing to clear.",
        )

    if request.form.get("confirm") != "yes":
        page = render_template("schedule/clear_confirm.html", term=term, count=len(section_ids))
        return page, 200

    clear_workspace(term.term_id)
    return render_page(
        terms, term, kind="success",
        message="The workspace was cleared. Your saved schedule was not deleted.",
    )


# ================= helpers =================


def data_dir() -> str:
    return current_app.config["DATA_DIR"]


def load_terms() -> Tuple[List[Term], bool]:
    """All terms, and True when they could not be read."""
    try:
        return ScheduleService(data_dir()).list_terms(), False
    except DataSourceError:
        logger.exception("Could not load the terms")
        return [], True


def pick_term(terms: List[Term], raw_value: Optional[str]) -> Tuple[Optional[Term], str]:
    """The chosen term, or the ACTIVE term when none was chosen. The second value is an error text."""
    if raw_value is None or raw_value.strip() == "":
        active = next((term for term in terms if term.status == "ACTIVE"), None)
        if active is None:
            return None, "Select a term to see your schedule."
        return active, ""

    if raw_value.isdigit():
        chosen = next((term for term in terms if term.term_id == int(raw_value)), None)
        if chosen is not None:
            return chosen, ""
    return None, "Select a valid term."


def render_page(
    terms: List[Term],
    term: Optional[Term],
    message: str = "",
    kind: str = "info",
    status: int = 200,
    load_failed: bool = False,
    saved: Any = None,
):
    """Show the schedule page. The validation panel appears only after a successful read (GR-1)."""
    context = dict(
        terms=terms, term=term, message=message, kind=kind, load_failed=load_failed,
        retry_url=request.full_path, summary=None, saved=None, offerings=[], chosen=[],
        issue_kinds=ISSUE_ORDER,
    )

    if term is not None and not load_failed:
        student = get_signed_in_user()
        section_ids = get_workspace(term.term_id)
        try:
            context["summary"] = ScheduleValidationService(data_dir()).validate(student.user_id, section_ids)
            context["saved"] = saved or ScheduleService(data_dir()).load(student.user_id, term.term_id)
            context["offerings"] = CourseModel(data_dir()).get_offerings(term.term_id)
            context["chosen"] = section_ids
        except DataSourceError:
            logger.exception("Could not validate the schedule")
            context.update(load_failed=True, summary=None, saved=None, offerings=[], chosen=[])
            status = 500

    return render_template("schedule/manage.html", **context), status
