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
