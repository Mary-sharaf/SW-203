"""Entry point of the Academic Course & Schedule Planner (Flask, MVC).

Folder roles:
    models/       Model: data access (CSV files) and business rules
    views/        View: HTML templates and static files
    controllers/  Controller: routes that read input, call models, render views
"""
from typing import Any, Dict, Optional

from flask import Flask

import config
from controllers.course_controller import course_bp
from controllers.home_controller import home_bp


def create_app(test_config: Optional[Dict[str, Any]] = None) -> Flask:
    """Build and configure the Flask application."""
    app = Flask(
        __name__,
        template_folder="views/templates",
        static_folder="views/static",
    )
    app.config["SECRET_KEY"] = config.SECRET_KEY
    app.config["DATA_DIR"] = config.DATA_DIR
    if test_config:
        app.config.update(test_config)

    app.register_blueprint(home_bp)
    app.register_blueprint(course_bp)
    return app


if __name__ == "__main__":
    create_app().run(debug=True)
