"""Storage of saved schedules (FR-11, FR-12).

Two CSV files, following the Design tables DraftSchedules and DraftScheduleItems:
  draft_schedules.csv       draft_id, student_id, term_id, name, created_at, updated_at
  draft_schedule_items.csv  draft_id, section_id

Rules (Design 4.4.2):
- At most one saved schedule per student and term. Saving again replaces the sections.
- A save changes only these two files, never offerings or history (GR-3).
- If a save fails, the previously saved schedule stays unchanged.
- The validation status is not stored; it is recalculated on every load.

The files are created on the first save. A missing file means nothing is saved yet; a file
that exists but is damaged is a data failure (DataSourceError).
"""
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

from models.csv_store import DataSourceError, read_rows, to_int, write_rows

DRAFTS_FILE = "draft_schedules.csv"
ITEMS_FILE = "draft_schedule_items.csv"
DRAFT_COLUMNS = ["draft_id", "student_id", "term_id", "name", "created_at", "updated_at"]
ITEM_COLUMNS = ["draft_id", "section_id"]
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


@dataclass(frozen=True)
class SavedSchedule:
    draft_id: int
    student_id: int
    term_id: int
    section_ids: Tuple[int, ...]
    created_at: str
    updated_at: str


class ScheduleRepository:
    def __init__(self, data_dir: str) -> None:
        self._data_dir = data_dir

    def find(self, student_id: int, term_id: int) -> Optional[SavedSchedule]:
        """The saved schedule of this student for this term, or None. Never another student's."""
        drafts = self._read_drafts()
        draft = next(
            (row for row in drafts
             if to_int(row["student_id"], "student_id") == student_id
             and to_int(row["term_id"], "term_id") == term_id),
            None,
        )
        if draft is None:
            return None

        draft_id = to_int(draft["draft_id"], "draft_id")
        section_ids = tuple(
            to_int(item["section_id"], "section_id")
            for item in self._read_items()
            if to_int(item["draft_id"], "draft_id") == draft_id
        )
        return SavedSchedule(
            draft_id=draft_id,
            student_id=student_id,
            term_id=term_id,
            section_ids=section_ids,
            created_at=draft["created_at"],
            updated_at=draft["updated_at"],
        )

    def save(
        self, student_id: int, term_id: int, section_ids: Sequence[int], saved_at: datetime
    ) -> SavedSchedule:
        """Create or replace the saved schedule. On failure the old schedule is left as it was."""
        drafts = self._read_drafts()
        items = self._read_items()  # everything is read before anything is written

        existing = next(
            (row for row in drafts
             if to_int(row["student_id"], "student_id") == student_id
             and to_int(row["term_id"], "term_id") == term_id),
            None,
        )
        stamp = saved_at.strftime(TIME_FORMAT)
        unique_ids = sorted(set(section_ids))

        if existing is None:
            draft_id = max([to_int(row["draft_id"], "draft_id") for row in drafts], default=0) + 1
            created_at = stamp
            new_drafts = drafts + [{
                "draft_id": str(draft_id), "student_id": str(student_id), "term_id": str(term_id),
                "name": "", "created_at": stamp, "updated_at": stamp,
            }]
        else:
            draft_id = to_int(existing["draft_id"], "draft_id")
            created_at = existing["created_at"]
            new_drafts = [
                {**row, "updated_at": stamp} if row is existing else row for row in drafts
            ]

        new_items = [row for row in items if to_int(row["draft_id"], "draft_id") != draft_id]
        new_items += [{"draft_id": str(draft_id), "section_id": str(sid)} for sid in unique_ids]

        # Items first, then the schedule row. If the second write fails, put the old items back.
        write_rows(self._data_dir, ITEMS_FILE, ITEM_COLUMNS, new_items)
        try:
            write_rows(self._data_dir, DRAFTS_FILE, DRAFT_COLUMNS, new_drafts)
        except DataSourceError:
            try:
                write_rows(self._data_dir, ITEMS_FILE, ITEM_COLUMNS, items)
            except DataSourceError:
                pass  # the original error below is the one to report
            raise

        return SavedSchedule(draft_id, student_id, term_id, tuple(unique_ids), created_at, stamp)

    # ----- reading -----

    def _read_drafts(self) -> List[Dict[str, str]]:
        return self._read(DRAFTS_FILE, DRAFT_COLUMNS)

    def _read_items(self) -> List[Dict[str, str]]:
        return self._read(ITEMS_FILE, ITEM_COLUMNS)

    def _read(self, file_name: str, columns: List[str]) -> List[Dict[str, str]]:
        if not os.path.exists(os.path.join(self._data_dir, file_name)):
            return []  # created on the first save
        rows = read_rows(self._data_dir, file_name)
        for row in rows:
            if any(row.get(column) is None for column in columns):
                raise DataSourceError(file_name + " has a missing column or value")
        return rows
