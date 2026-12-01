"""Shared pytest fixtures: make /src importable and provide a test client."""
import os
import sys

import pytest
from flask import Flask
from flask.testing import FlaskClient

SRC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
sys.path.insert(0, SRC_DIR)

from app import create_app  # noqa: E402


@pytest.fixture
def app() -> Flask:
    # Student 1001 stands in for a signed-in student until sign-in (FR-19) is merged.
    return create_app({"TESTING": True, "DEMO_STUDENT_ID": 1001})


@pytest.fixture
def client(app: Flask) -> FlaskClient:
    return app.test_client()
