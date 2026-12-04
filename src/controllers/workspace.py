"""The schedule workspace: the sections the student is currently working with, per term.

The workspace is kept in the signed-in user's session, so it belongs to one student only.
It is NOT the saved schedule: clearing it (FR-13) never deletes a saved schedule (FR-11).

TODO(when the Schedule Builder, FR-03/FR-07 by Member 2, is merged): let the builder
read and write the workspace through these three functions.
"""
from typing import List

from flask import session

_KEY = "workspace"


def get_workspace(term_id: int) -> List[int]:
    stored = session.get(_KEY, {})
    ids = stored.get(str(term_id), []) if isinstance(stored, dict) else []
    return [value for value in ids if isinstance(value, int)]


def set_workspace(term_id: int, section_ids: List[int]) -> None:
    stored = dict(session.get(_KEY, {}))
    stored[str(term_id)] = list(dict.fromkeys(section_ids))  # no repeats, order kept
    session[_KEY] = stored


def clear_workspace(term_id: int) -> None:
    set_workspace(term_id, [])
