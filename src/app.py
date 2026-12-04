"""Entry point of the Academic Course & Schedule Planner (Flask, MVC).

Folder roles:
    models/       Model: data access (CSV files) and business rules
    views/        View: HTML templates and static files
    controllers/  Controller: routes that read input, call models, render views
"""
from typing import Any, Dict, Optional

from flask import Flask

import config
from controllers.access_controller import access_bp
from controllers.auth_controller import auth_bp
from controllers.course_controller import course_bp
from controllers.gpa_controller import gpa_bp
from controllers.home_controller import home_bp
from controllers.prerequisite_controller import prerequisites_bp
from controllers.schedule_controller import schedule_bp
from controllers.schedule_management_controller import schedule_manage_bp
from controllers.term_controller import term_bp


def create_app(test_config: Optional[Dict[str, Any]] = None) -> Flask:
    """Build and configure the Flask application."""
    app = Flask(
        __name__,
        template_folder="views/templates",
        static_folder="views/static",
    )
    app.config["SECRET_KEY"] = config.SECRET_KEY
    app.config["DATA_DIR"] = config.DATA_DIR
    app.config["DEMO_STUDENT_ID"] = config.DEMO_STUDENT_ID
    # The browser sends the session cookie only with requests from this site, which blocks
    # forms on other sites from posting as the signed-in user (FR-19, NFR-02).
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    if test_config:
        app.config.update(test_config)

    app.register_blueprint(home_bp)
    app.register_blueprint(course_bp)
    app.register_blueprint(prerequisites_bp)
    app.register_blueprint(gpa_bp)
    app.register_blueprint(schedule_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(access_bp)
    app.register_blueprint(term_bp)
    app.register_blueprint(schedule_bp)
    app.register_blueprint(schedule_manage_bp)
    return app


if __name__ == "__main__":
    # Local development run only. TODO(remove when sign-in, FR-19, is merged): use sample
    # student 1001 unless PLANNER_DEMO_STUDENT_ID chooses another one.
    create_app({"DEMO_STUDENT_ID": config.DEMO_STUDENT_ID or 1001}).run(debug=True)
