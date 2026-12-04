"""Access Control page: the administrator gives and takes role permissions (FR-19, UC-19)."""
import logging

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for

from controllers.auth import permission_required, save_audit_entry
from models.access_control_model import AccessControlModel, PermissionChangeError
from models.audit_log_model import PERMISSION_GIVEN, PERMISSION_TAKEN
from models.csv_store import DataSourceError

logger = logging.getLogger(__name__)

access_bp = Blueprint("access", __name__, url_prefix="/admin/access")


@access_bp.route("")
@permission_required("access_control", "manage")
def show_access_control_page():
    return render_access_page()


@access_bp.route("/add", methods=["POST"])
@permission_required("access_control", "manage")
def give_permission():
    return change_permission(give=True)


@access_bp.route("/remove", methods=["POST"])
@permission_required("access_control", "manage")
def take_permission():
    return change_permission(give=False)


def change_permission(give: bool):
    model = AccessControlModel(current_app.config["DATA_DIR"])
    role_code = request.form.get("role_code", "")
    permission_id = request.form.get("permission_id", "")

    try:
        if not permission_id.isdigit():
            raise PermissionChangeError("Select a permission.")
        if give:
            change = model.give_permission_to_role(role_code, int(permission_id))
        else:
            change = model.take_permission_from_role(role_code, int(permission_id))
    except PermissionChangeError as error:
        return render_access_page(error=str(error), status=400)
    except DataSourceError:
        logger.exception("Could not save the permission change")
        return render_access_page(error="The change could not be saved. Nothing was changed.", status=500)

    save_audit_entry(
        PERMISSION_GIVEN if give else PERMISSION_TAKEN,
        "role_permission",
        change.role.role_code + ":" + str(change.permission.permission_id),
        change.permission.label,
    )
    word = "granted to" if give else "removed from"
    flash(change.permission.label + " " + word + " " + change.role.role_name + ".")
    return redirect(url_for("access.show_access_control_page"))


def render_access_page(error: str = "", status: int = 200):
    model = AccessControlModel(current_app.config["DATA_DIR"])
    try:
        roles = model.get_all_roles()
        permissions = model.get_all_permissions()
        role_permissions = model.get_role_permissions()
    except DataSourceError:
        logger.exception("Could not load the access-control data")
        return render_template("access/manage.html", load_failed=True, retry_url=request.path), 500

    page = render_template(
        "access/manage.html",
        roles=roles,
        permissions=permissions,
        mappings=role_permissions,
        error=error,
        load_failed=False,
    )
    return page, status
