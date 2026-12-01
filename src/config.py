"""Application settings shared by all modules."""
import os
import secrets
from typing import Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Folder that holds the CSV files used as the data store (Design 4.4.2).
DATA_DIR = os.environ.get("PLANNER_DATA_DIR", os.path.join(BASE_DIR, "data"))


def _read_demo_student_id() -> Optional[int]:
    """Read PLANNER_DEMO_STUDENT_ID. Missing or invalid values turn the demo student off."""
    raw_value = os.environ.get("PLANNER_DEMO_STUDENT_ID", "").strip()
    try:
        value = int(raw_value)
    except ValueError:
        return None
    return value if value > 0 else None


# TODO(remove when sign-in, FR-19 by Member 4, is merged): the student used when nobody is
# signed in. Off by default, so a visitor never sees anyone's grades without signing in.
DEMO_STUDENT_ID = _read_demo_student_id()

# Read the session key from the environment so no secret is stored in the code.
# Without it, a random key is created on each start (sessions end on restart).
SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
