"""The audit log: a list of important events that is only ever added to (FR-19, FR-20)."""
from datetime import datetime, timezone
from typing import Optional

from models.csv_store import append_row

AUDIT_FILE = "audit_logs.csv"
AUDIT_COLUMNS = ["occurred_at", "user_id", "event_type", "entity_type", "entity_id", "details"]

# Event names
ACCESS_DENIED = "ACCESS_DENIED"
PERMISSION_GIVEN = "ROLE_PERMISSION_ADDED"
PERMISSION_TAKEN = "ROLE_PERMISSION_REMOVED"
TERM_DATES_CHANGED = "TERM_DATES_CHANGED"
WINDOW_ADDED = "REGISTRATION_WINDOW_ADDED"
WINDOW_REMOVED = "REGISTRATION_WINDOW_REMOVED"


class AuditLogModel:
    def __init__(self, data_dir: str) -> None:
        self.data_dir = data_dir

    def add_entry(
        self,
        event_type: str,
        user_id: Optional[int],
        entity_type: str,
        entity_id: str,
        details: str = "",
    ) -> None:
        """Add one line to the log, stamped with the current time in UTC."""
        append_row(
            self.data_dir,
            AUDIT_FILE,
            AUDIT_COLUMNS,
            {
                "occurred_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "user_id": "" if user_id is None else str(user_id),
                "event_type": event_type,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "details": details,
            },
        )
