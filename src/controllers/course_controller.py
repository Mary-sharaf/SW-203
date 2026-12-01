"""Controller for viewing course offerings (FR-01, UC-01)."""
import logging
import re
from typing import Any, List, Optional, Tuple

from flask import Blueprint, current_app, render_template, request

from models.course_model import CourseModel, CourseOffering, Term
from models.csv_store import DataSourceError

logger = logging.getLogger(__name__)

course_bp = Blueprint("courses", __name__)

KEYWORD_MAX_LENGTH = 50
KEYWORD_PATTERN = re.compile(r"[A-Za-z0-9 \-]*")
KEYWORD_ERROR = (
    "Search text can contain letters, numbers, spaces and hyphens, "
    "up to " + str(KEYWORD_MAX_LENGTH) + " characters."
)


@course_bp.route("/courses")
def offerings() -> Tuple[str, int]:
    model = CourseModel(current_app.config["DATA_DIR"])
    raw_term_id = request.args.get("term_id", "").strip()
    keyword = request.args.get("keyword", "")

    try:
        terms = model.list_terms()
        if not raw_term_id:
            return _render(terms, message=("info", "Select a semester to view course offerings."))

        term = _find_term(terms, raw_term_id)
        if term is None:
            return _render(terms, message=("error", "Select a valid semester."), status=400)

        offerings_in_term = model.get_offerings(term.term_id)
    except DataSourceError:
        logger.exception("Course offerings could not be loaded")
        return _render([], load_failed=True, status=500)

    return _render_results(terms, term, offerings_in_term, keyword)


def _render_results(
    terms: List[Term], term: Term, offerings_in_term: List[CourseOffering], keyword: str
) -> Tuple[str, int]:
    context = {"selected_term": term, "keyword": keyword}

    if not _is_valid_keyword(keyword):
        # Keep showing the semester's offerings and do not apply the invalid filter.
        return _render(
            terms, offerings=offerings_in_term, message=("error", KEYWORD_ERROR),
            status=400, **context,
        )

    if not offerings_in_term:
        notice = "No course offerings are recorded for " + term.name + "."
        return _render(terms, message=("notice", notice), **context)

    matches = CourseModel.filter_offerings(offerings_in_term, keyword)
    if not matches:
        message = 'No matching courses for "' + keyword.strip() + '" in ' + term.name + "."
        return _render(terms, message=("info", message), **context)

    return _render(terms, offerings=matches, **context)


def _find_term(terms: List[Term], raw_term_id: str) -> Optional[Term]:
    # isascii() rejects digit-like characters such as "²" that int() cannot read.
    if not (raw_term_id.isascii() and raw_term_id.isdigit()):
        return None
    term_id = int(raw_term_id)
    return next((term for term in terms if term.term_id == term_id), None)


def _is_valid_keyword(keyword: str) -> bool:
    # fullmatch, unlike match with "$", also rejects a trailing newline.
    return len(keyword) <= KEYWORD_MAX_LENGTH and bool(KEYWORD_PATTERN.fullmatch(keyword))


def _render(terms: List[Term], status: int = 200, **context: Any) -> Tuple[str, int]:
    page = render_template(
        "courses/offerings.html",
        terms=terms,
        selected_term=context.get("selected_term"),
        keyword=context.get("keyword", ""),
        offerings=context.get("offerings", []),
        message=context.get("message"),
        load_failed=context.get("load_failed", False),
        retry_url=request.full_path,
    )
    return page, status
