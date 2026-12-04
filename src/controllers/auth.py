"""Who is signed in, and the permission check for protected pages (FR-19, NFR-02).

Protect any page with one line:

    @permission_required("terms", "manage")
    def manage_terms():
        scope = g.permission_scope   # "OWN", "ADVISEES", "DEPARTMENT" or "ALL"

- Nobody signed in              -> HTTP 401 and a sign-in link.
- Signed in, permission missing -> HTTP 403, no data shown, and the denial is audited.
- Permissions cannot be read    -> HTTP 500, nobody gets in (fail safe).
"""
import logging
from functools import wraps
from typing import Optional

from flask import current_app, g, render_template, request, session

from models.access_control_model import AccessControlModel
from models.audit_log_model import ACCESS_DENIED, AuditLogModel
from models.csv_store import DataSourceError
from models.user_model import User, UserModel

logger = logging.getLogger(__name__)


def get_signed_in_user() -> Optional[User]:
    """The signed-in user, or None. An inactive or deleted account counts as signed out."""
    if "signed_in_user" in g:
        return g.signed_in_user

    user = None
    user_id = session.get("user_id")
    if isinstance(user_id, int):
        try:
            user = UserModel(current_app.config["DATA_DIR"]).find_user_by_id(user_id)
        except DataSourceError:
            logger.exception("Could not load the signed-in user")
        if user is not None and not user.is_active:
            user = None

    g.signed_in_user = user  # remember it for the rest of this request
    return user


def permission_required(resource: str, action: str):
    """Let the page open only for a signed-in user whose role holds resource/action.

    How it works: Flask calls check_then_open_page instead of the page. It runs the checks
    below, and only when they pass does it call the real page function.
    """

    def decorator(page_function):
        @wraps(page_function)
        def check_then_open_page(*args, **kwargs):
            # Check 1: is someone signed in?
            user = get_signed_in_user()
            if user is None:
                return show_access_error(401)

            # Check 2: does the user's role hold this permission?

            try:
                scope = AccessControlModel(current_app.config["DATA_DIR"]).find_allowed_scope(
                    user.role_code, resource, action
                )
            except DataSourceError:
                logger.exception("Could not load the permissions")
                return show_access_error(500)

            if scope is None:
                save_audit_entry(
                    ACCESS_DENIED,
                    "permission",
                    resource + ":" + action,
                    "role " + user.role_code + " requested " + request.method + " " + request.path,
                )
                return show_access_error(403)

            g.permission_scope = scope
            return page_function(*args, **kwargs)

        return check_then_open_page

    return decorator


def save_audit_entry(event_type: str, entity_type: str, entity_id: str, details: str = "") -> None:
    """Write an audit-log line for the signed-in user. A write failure is logged, not shown."""
    user = get_signed_in_user()
    try:
        AuditLogModel(current_app.config["DATA_DIR"]).add_entry(
            event_type, user.user_id if user else None, entity_type, entity_id, details
        )
    except DataSourceError:
        logger.exception("Could not write to the audit log")


def show_access_error(status: int):
    page = render_template("auth/access_error.html", status=status, next_url=request.path)
    return page, status
