"""Save and load of the proposed schedule (FR-11, FR-12, UC-11, UC-12).

Clearing the workspace (FR-13) lives in the controller's workspace helper, because the
workspace is only the current working selection. Clearing never touches a saved schedule.
"""
from datetime import datetime
from typing import Dict, List, Optional, Sequence

from models.course_model import CourseModel, Term
from models.csv_store import DataSourceError, read_rows, to_int
from models.schedule_repository import SavedSchedule, ScheduleRepository


class ScheduleSaveError(Exception):
    """The schedule cannot be saved. The message tells the student why (HTTP 400)."""


class ScheduleService:
    def __init__(self, data_dir: str) -> None:
        self._data_dir = data_dir
        self._courses = CourseModel(data_dir)
        self._repository = ScheduleRepository(data_dir)

    def list_terms(self) -> List[Term]:
        return self._courses.list_terms()

    def find_term(self, term_id: int) -> Optional[Term]:
        return next((term for term in self._courses.list_terms() if term.term_id == term_id), None)

    def save(
        self, student_id: int, term_id: int, section_ids: Sequence[int], saved_at: datetime
    ) -> SavedSchedule:
        """Store the workspace as the student's schedule for the term (replaces the old one)."""
        if len(section_ids) == 0:
            raise ScheduleSaveError("Your workspace is empty. Select at least one section before saving.")

        term = self.find_term(term_id)
        if term is None:
            raise ScheduleSaveError("Select a valid term before saving.")

        # Every section must exist and belong to the term of the schedule (Design FR-11).
        term_of_section: Dict[int, int] = {
            to_int(row["section_id"], "section_id"): to_int(row["term_id"], "term_id")
            for row in read_rows(self._data_dir, "sections.csv")
        }
        for section_id in section_ids:
            if section_id not in term_of_section:
                raise ScheduleSaveError("Section " + str(section_id) + " does not exist, so nothing was saved.")
            if term_of_section[section_id] != term_id:
                raise ScheduleSaveError(
                    "Section " + str(section_id) + " is not offered in " + term.name + ", so nothing was saved."
                )

        return self._repository.save(student_id, term_id, section_ids, saved_at)

    def load(self, student_id: int, term_id: int) -> Optional[SavedSchedule]:
        """The student's saved schedule for the term, or None when nothing is saved."""
        return self._repository.find(student_id, term_id)
