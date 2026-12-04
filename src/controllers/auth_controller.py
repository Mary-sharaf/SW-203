"""Sign-in and sign-out pages (FR-19)."""
import logging

from flask import Blueprint, current_app, redirect, render_template, request, session, url_for

from controllers.auth import get_signed_in_user
from models.csv_store import DataSourceError
from models.user_model import UserModel

logger = logging.getLogger(__name__)

auth_bp = Blueprint("auth", __name__)


@auth_bp.app_context_processor
def share_signed_in_user_with_all_pages():
    return {"current_user": get_signed_in_user()}


@auth_bp.route("/login", methods=["GET", "POST"])
def sign_in():
    next_page = request.values.get("next", "")
    if not is_page_on_this_site(next_page):
        next_page = ""

    if request.method == "GET":
        return render_template("auth/login.html", next_url=next_page, email="")

    email = request.form.get("email", "")
    password = request.form.get("password", "")
    try:
        user = UserModel(current_app.config["DATA_DIR"]).check_email_and_password(email, password)
    except DataSourceError:
        logger.exception("Could not load the user accounts")
        page = render_template("auth/login.html", next_url=next_page, email=email, load_failed=True)
        return page, 500

    if user is None:
        page = render_template("auth/login.html", next_url=next_page, email=email, login_failed=True)
        return page, 401

    # Start a fresh session so an old session cannot be reused after signing in.
    session.clear()
    session["user_id"] = user.user_id
    return redirect(next_page or url_for("home.index"))


@auth_bp.route("/logout", methods=["POST"])
def sign_out():
    session.clear()
    return redirect(url_for("home.index"))


def is_page_on_this_site(link: str) -> bool:
    """True for a path like "/gpa". False for links to other sites like "//evil.com"."""
    link = (link or "").strip()
    return link.startswith("/") and not link.startswith("//") and "\\" not in link
