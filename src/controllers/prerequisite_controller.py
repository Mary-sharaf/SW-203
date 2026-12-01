"""Controller for checking a course's prerequisites (FR-02, UC-02)."""
import logging
import re
from typing import Any, List, Tuple

from flask import Blueprint, current_app, render_template, request

from controllers.current_student import current_student_id
from models.course_model import CourseModel, CourseSummary
from models.csv_store import DataSourceError
from models.prerequisite_service import PrerequisiteService

logger = logging.getLogger(__name__)

prerequisites_bp = Blueprint("prerequisites", __name__)

COURSE_CODE_PATTERN = re.compile(r"[A-Za-z]{2,6}[0-9]{3}")


@prerequisites_bp.route("/prerequisites")
def check_page() -> Tuple[str, int]:
    data_dir = current_app.config["DATA_DIR"]
    course_code = request.args.get("course", "").strip()

    try:
        courses = CourseModel(data_dir).list_courses()
        if not course_code:
            return _render(courses, message=("info", "Select a course to check its prerequisites."))
        if not COURSE_CODE_PATTERN.fullmatch(course_code):
            message = "Enter a valid course code, for example CSAI201."
            return _render(courses, message=("error", message), status=400)

        student_id = current_student_id()
        if student_id is None:
            message = "Sign in to check prerequisites against your completed courses."
            return _render(courses, message=("error", message), status=401)

        result = PrerequisiteService(data_dir).check(student_id, course_code)
    except DataSourceError:
        logger.exception("Prerequisite check could not be completed")
        return _render([], load_failed=True, status=500)

    if result is None:
        message = course_code.upper() + " is not in the course catalog."
        return _render(courses, message=("error", message), selected=course_code, status=404)
    return _render(courses, result=result, selected=result.course_code)


def _render(courses: List[CourseSummary], status: int = 200, **context: Any) -> Tuple[str, int]:
    page = render_template(
        "prerequisites/check.html",
        courses=courses,
        selected=context.get("selected", "").upper(),
        result=context.get("result"),
        message=context.get("message"),
        load_failed=context.get("load_failed", False),
        retry_url=request.full_path,
    )
    return page, status
