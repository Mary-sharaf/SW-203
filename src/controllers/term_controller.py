"""Term dates and registration windows (FR-20, UC-20).

- /admin/terms   staff with terms/manage set term dates and registration windows
- /registration  a student sees, per term, whether they may register right now
"""
import logging
from datetime import datetime

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for

from controllers.auth import get_signed_in_user, permission_required, save_audit_entry
from models.audit_log_model import TERM_DATES_CHANGED, WINDOW_ADDED, WINDOW_REMOVED
from models.csv_store import DataSourceError
from models.term_model import TermModel, TermSetupError, count_earned_credits, show_time

logger = logging.getLogger(__name__)

term_bp = Blueprint("terms", __name__)


def get_server_time() -> datetime:
    """The server clock. Tests can fix it with the FIXED_NOW setting."""
    return current_app.config.get("FIXED_NOW") or datetime.now()


# ---------- staff pages ----------


@term_bp.route("/admin/terms")
@permission_required("terms", "manage")
def show_term_settings_page():
    return render_term_settings_page()


@term_bp.route("/admin/terms/<int:term_id>/dates", methods=["POST"])
@permission_required("terms", "manage")
def change_term_dates(term_id: int):
    model = TermModel(current_app.config["DATA_DIR"])
    try:
        term = model.change_term_dates(
            term_id,
            request.form.get("start_date", ""),
            request.form.get("end_date", ""),
            request.form.get("add_drop_deadline", ""),
        )
    except TermSetupError as error:
        return render_term_settings_page(error=str(error), status=400)
    except DataSourceError:
        logger.exception("Could not save the term dates")
        return render_term_settings_page(error="The dates could not be saved. Nothing was changed.", status=500)

    details = str(term.start_date) + " to " + str(term.end_date) + ", add/drop " + str(term.add_drop_deadline)
    save_audit_entry(TERM_DATES_CHANGED, "term", str(term.term_id), details)
    flash("Dates of " + term.name + " saved.")
    return redirect(url_for("terms.show_term_settings_page"))


@term_bp.route("/admin/terms/windows/add", methods=["POST"])
@permission_required("terms", "manage")
def add_registration_window():
    model = TermModel(current_app.config["DATA_DIR"])
    term_id = request.form.get("term_id", "")
    try:
        if not term_id.isdigit():
            raise TermSetupError("Select a term.")
        window = model.add_registration_window(
            int(term_id),
            request.form.get("opens_at", ""),
            request.form.get("closes_at", ""),
            request.form.get("min_earned_credits", ""),
            request.form.get("max_earned_credits", ""),
        )
    except TermSetupError as error:
        return render_term_settings_page(error=str(error), status=400)
    except DataSourceError:
        logger.exception("Could not save the registration window")
        return render_term_settings_page(error="The window could not be saved. Nothing was changed.", status=500)

    details = show_time(window.opens_at) + " to " + show_time(window.closes_at) + ", credits " + window.credit_range
    save_audit_entry(WINDOW_ADDED, "registration_window", str(window.window_id), details)
    flash("Registration window " + str(window.window_id) + " added.")
    return redirect(url_for("terms.show_term_settings_page"))


@term_bp.route("/admin/terms/windows/<int:window_id>/remove", methods=["POST"])
@permission_required("terms", "manage")
def remove_registration_window(window_id: int):
    model = TermModel(current_app.config["DATA_DIR"])
    try:
        window = model.remove_registration_window(window_id)
    except TermSetupError as error:
        return render_term_settings_page(error=str(error), status=400)
    except DataSourceError:
        logger.exception("Could not remove the registration window")
        return render_term_settings_page(error="The window could not be removed. Nothing was changed.", status=500)

    save_audit_entry(WINDOW_REMOVED, "registration_window", str(window.window_id))
    flash("Registration window " + str(window.window_id) + " removed.")
    return redirect(url_for("terms.show_term_settings_page"))


def render_term_settings_page(error: str = "", status: int = 200):
    model = TermModel(current_app.config["DATA_DIR"])
    try:
        terms = model.get_all_terms()
        windows = model.get_registration_windows()
    except DataSourceError:
        logger.exception("Could not load the terms")
        return render_template("terms/manage.html", load_failed=True, retry_url=request.path), 500

    term_names = {term.term_id: term.name for term in terms}
    page = render_template(
        "terms/manage.html",
        terms=terms,
        windows=windows,
        term_names=term_names,
        server_time=show_time(get_server_time()),
        error=error,
        load_failed=False,
    )
    return page, status


# ---------- student page ----------


@term_bp.route("/registration")
@permission_required("registration", "check")
def show_my_registration_status():
    student = get_signed_in_user()
    now = get_server_time()
    model = TermModel(current_app.config["DATA_DIR"])
    try:
        earned_credits = count_earned_credits(current_app.config["DATA_DIR"], student.user_id)
        upcoming_terms = [t for t in model.get_all_terms() if t.status in ("ACTIVE", "PLANNED")]
        results = [
            (term, model.check_registration(term.term_id, earned_credits, now))
            for term in upcoming_terms
        ]
    except DataSourceError:
        # Fail safe: when the data cannot be read, nobody is told they may register.
        logger.exception("Could not check the registration windows")
        return render_template("terms/registration.html", load_failed=True, retry_url=request.path), 500

    return render_template(
        "terms/registration.html",
        results=results,
        earned_credits=earned_credits,
        server_time=show_time(now),
        load_failed=False,
    )
