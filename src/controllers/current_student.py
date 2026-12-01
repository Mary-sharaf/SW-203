"""Finds the student the current request is for.

The sign-in feature (FR-19, Member 4) stores the signed-in user's id in session["user_id"].
Until it is merged, DEMO_STUDENT_ID in the configuration stands in for a signed-in student.
Set DEMO_STUDENT_ID to None once sign-in is available.
"""
from typing import Optional

from flask import current_app, session


def current_student_id() -> Optional[int]:
    user_id = session.get("user_id")
    if isinstance(user_id, int) and user_id > 0:
        return user_id
    return current_app.config.get("DEMO_STUDENT_ID")
