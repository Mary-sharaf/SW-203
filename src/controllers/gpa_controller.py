"""Controller for the estimated GPA (FR-05, UC-05)."""
import logging
from typing import Any, Tuple

from flask import Blueprint, current_app, render_template, request

from controllers.current_student import current_student_id
from models.csv_store import DataSourceError
from models.gpa_model import GpaModel

logger = logging.getLogger(__name__)

gpa_bp = Blueprint("gpa", __name__)


@gpa_bp.route("/gpa")
def estimate() -> Tuple[str, int]:
    student_id = current_student_id()
    if student_id is None:
        return _render(sign_in_required=True, status=401)

    try:
        result = GpaModel(current_app.config["DATA_DIR"]).calculate(student_id)
    except DataSourceError:
        logger.exception("GPA could not be calculated")
        return _render(load_failed=True, status=500)

    return _render(result=result)


def _render(status: int = 200, **context: Any) -> Tuple[str, int]:
    page = render_template(
        "gpa/estimate.html",
        result=context.get("result"),
        sign_in_required=context.get("sign_in_required", False),
        load_failed=context.get("load_failed", False),
        retry_url=request.full_path,
    )
    return page, status
