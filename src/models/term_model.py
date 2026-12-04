"""Academic terms and registration windows (FR-20, UC-20).

Files used:
- terms.csv                 start and end date of each term (shared with Member 1)
- add_drop_deadlines.csv    the add/drop deadline of each term
- registration_windows.csv  when registration opens and closes, and for which earned credits

A student may register for a term only while one of its windows is open (by server time)
and their earned credits are inside that window's range.
"""
from dataclasses import dataclass
from datetime import date, datetime
from typing import List, Optional

from models.csv_store import DataSourceError, read_rows, write_rows
from models.grade_scale import GRADE_POINTS

DATE_FORMAT = "%Y-%m-%d"        # example: 2027-02-18
TIME_FORMAT = "%Y-%m-%d %H:%M"  # example: 2027-02-18 23:59

TERM_COLUMNS = ["term_id", "name", "start_date", "end_date", "status"]
DEADLINE_COLUMNS = ["term_id", "add_drop_deadline"]
WINDOW_COLUMNS = ["window_id", "term_id", "opens_at", "closes_at", "min_earned_credits", "max_earned_credits"]

NO_LIMIT = 10**9  # used as the maximum when a window has no upper credit limit


@dataclass
class Term:
    term_id: int
    name: str
    start_date: date
    end_date: date
    add_drop_deadline: Optional[date]  # None when not recorded
    status: str


@dataclass
class RegistrationWindow:
    window_id: int
    term_id: int
    opens_at: datetime
    closes_at: datetime
    min_credits: int
    max_credits: Optional[int]  # None means no upper limit

    def is_open_at(self, now: datetime) -> bool:
        return self.opens_at <= now <= self.closes_at

    def highest_credits(self) -> int:
        if self.max_credits is None:
            return NO_LIMIT
        return self.max_credits

    def allows_credits(self, credits: int) -> bool:
        return self.min_credits <= credits <= self.highest_credits()

    @property
    def credit_range(self) -> str:
        if self.max_credits is None:
            return str(self.min_credits) + " or more"
        return str(self.min_credits) + " to " + str(self.max_credits)


@dataclass
class RegistrationCheck:
    allowed: bool
    reason: str


class TermSetupError(Exception):
    """A term or window change was refused. The message tells the user why."""


class TermModel:
    def __init__(self, data_dir: str) -> None:
        self.data_dir = data_dir

    # ================= terms =================

    def get_all_terms(self) -> List[Term]:
        try:
            deadlines = {}
            for row in read_rows(self.data_dir, "add_drop_deadlines.csv"):
                deadlines[int(row["term_id"])] = read_date(row["add_drop_deadline"])

            terms = []
            for row in read_rows(self.data_dir, "terms.csv"):
                term_id = int(row["term_id"])
                term = Term(
                    term_id=term_id,
                    name=row["name"].strip(),
                    start_date=read_date(row["start_date"]),
                    end_date=read_date(row["end_date"]),
                    add_drop_deadline=deadlines.get(term_id),
                    status=row["status"].strip().upper(),
                )
                terms.append(term)
        except (KeyError, ValueError, AttributeError) as error:
            raise DataSourceError("The term files have a missing column or a bad date") from error

        terms.sort(key=lambda term: term.start_date)
        return terms

    def find_term(self, term_id: int) -> Optional[Term]:
        for term in self.get_all_terms():
            if term.term_id == term_id:
                return term
        return None

    def change_term_dates(self, term_id: int, start: str, end: str, deadline: str) -> Term:
        """Save new dates for a term after checking them."""
        if self.find_term(term_id) is None:
            raise TermSetupError("Unknown term.")

        start_date = parse_date_or_refuse(start, "start date")
        end_date = parse_date_or_refuse(end, "end date")
        deadline_date = parse_date_or_refuse(deadline, "add/drop deadline")

        # Rule 1: the term starts before it ends.
        if start_date >= end_date:
            raise TermSetupError("The start date must be before the end date.")

        # Rule 2: the add/drop deadline is inside the term.
        if deadline_date < start_date or deadline_date > end_date:
            raise TermSetupError("The add/drop deadline must be between the start and end dates.")

        # Rule 3: the term does not overlap another term.
        for other in self.get_all_terms():
            if other.term_id == term_id:
                continue
            if start_date <= other.end_date and other.start_date <= end_date:
                raise TermSetupError("These dates overlap with " + other.name + ".")

        self.save_term_dates(term_id, start_date, end_date, deadline_date)
        return self.find_term(term_id)

    # ================= registration windows =================

    def get_registration_windows(self, term_id: Optional[int] = None) -> List[RegistrationWindow]:
        """All windows, or only the windows of one term."""
        windows = []
        try:
            for row in read_rows(self.data_dir, "registration_windows.csv"):
                max_text = row["max_earned_credits"].strip()
                if max_text == "":
                    max_credits = None
                else:
                    max_credits = int(max_text)

                window = RegistrationWindow(
                    window_id=int(row["window_id"]),
                    term_id=int(row["term_id"]),
                    opens_at=datetime.strptime(row["opens_at"].strip(), TIME_FORMAT),
                    closes_at=datetime.strptime(row["closes_at"].strip(), TIME_FORMAT),
                    min_credits=int(row["min_earned_credits"]),
                    max_credits=max_credits,
                )
                if term_id is None or window.term_id == term_id:
                    windows.append(window)
        except (KeyError, ValueError, AttributeError) as error:
            raise DataSourceError("registration_windows.csv has a missing column or a bad value") from error

        windows.sort(key=lambda window: (window.term_id, window.opens_at))
        return windows

    def add_registration_window(
        self, term_id: int, opens_at: str, closes_at: str, min_credits: str, max_credits: str
    ) -> RegistrationWindow:
        term = self.find_term(term_id)
        if term is None:
            raise TermSetupError("Select a term.")

        opens = parse_time_or_refuse(opens_at, "opening time")
        closes = parse_time_or_refuse(closes_at, "closing time")

        # Rule 1: the window opens before it closes.
        if opens >= closes:
            raise TermSetupError("The window must open before it closes.")

        # Rule 2: the window closes by the add/drop deadline.
        if term.add_drop_deadline is not None and closes.date() > term.add_drop_deadline:
            raise TermSetupError(
                "The window must close by the add/drop deadline (" + str(term.add_drop_deadline) + ")."
            )

        # Rule 3: the credit range makes sense.
        lowest = parse_credits_or_refuse(min_credits, "minimum earned credits")
        if lowest is None:
            lowest = 0
        highest = parse_credits_or_refuse(max_credits, "maximum earned credits")
        if highest is not None and highest < lowest:
            raise TermSetupError("The maximum earned credits must not be below the minimum.")

        all_windows = self.get_registration_windows()
        new_window = RegistrationWindow(
            window_id=next_window_id(all_windows),
            term_id=term_id,
            opens_at=opens,
            closes_at=closes,
            min_credits=lowest,
            max_credits=highest,
        )

        # Rule 4: no two windows of a term are open at the same time for the same students.
        for other in all_windows:
            if other.term_id == term_id and windows_overlap(other, new_window):
                raise TermSetupError(
                    "This window overlaps window " + str(other.window_id) + " for the same students and times."
                )

        all_windows.append(new_window)
        self.save_windows(all_windows)
        return new_window

    def remove_registration_window(self, window_id: int) -> RegistrationWindow:
        all_windows = self.get_registration_windows()

        removed = None
        kept = []
        for window in all_windows:
            if window.window_id == window_id:
                removed = window
            else:
                kept.append(window)

        if removed is None:
            raise TermSetupError("Unknown registration window.")

        self.save_windows(kept)
        return removed

    def check_registration(self, term_id: int, earned_credits: int, now: datetime) -> RegistrationCheck:
        """Can a student with these earned credits register for this term right now?"""
        windows = self.get_registration_windows(term_id)
        if len(windows) == 0:
            return RegistrationCheck(False, "No registration window is set for this term.")

        open_windows = []
        for window in windows:
            if window.is_open_at(now):
                open_windows.append(window)

        # Case 1: no window is open right now.
        if len(open_windows) == 0:
            for window in windows:
                if window.opens_at > now and window.allows_credits(earned_credits):
                    return RegistrationCheck(False, "Registration is closed. It opens on " + show_time(window.opens_at) + ".")
            return RegistrationCheck(False, "Registration is closed.")

        # Case 2: a window is open and the student's credits fit it.
        for window in open_windows:
            if window.allows_credits(earned_credits):
                return RegistrationCheck(True, "Registration is open until " + show_time(window.closes_at) + ".")

        # Case 3: windows are open, but not for this student's credits.
        ranges = []
        for window in open_windows:
            ranges.append(window.credit_range)
        reason = (
            "Registration is open only for students with " + ", ".join(ranges)
            + " earned credits. You have " + str(earned_credits) + "."
        )
        return RegistrationCheck(False, reason)

    # ================= saving =================

    def save_term_dates(self, term_id: int, start: date, end: date, deadline: date) -> None:
        # 1) terms.csv: change only the start and end date of this term.
        term_rows = read_rows(self.data_dir, "terms.csv")
        for row in term_rows:
            if int(row["term_id"]) == term_id:
                row["start_date"] = str(start)
                row["end_date"] = str(end)
        write_rows(self.data_dir, "terms.csv", TERM_COLUMNS, term_rows)

        # 2) add_drop_deadlines.csv: replace this term's deadline.
        deadline_rows = []
        for row in read_rows(self.data_dir, "add_drop_deadlines.csv"):
            if int(row["term_id"]) != term_id:
                deadline_rows.append(row)
        deadline_rows.append({"term_id": str(term_id), "add_drop_deadline": str(deadline)})
        deadline_rows.sort(key=lambda row: int(row["term_id"]))
        write_rows(self.data_dir, "add_drop_deadlines.csv", DEADLINE_COLUMNS, deadline_rows)

    def save_windows(self, windows: List[RegistrationWindow]) -> None:
        windows = sorted(windows, key=lambda window: window.window_id)
        rows = []
        for window in windows:
            if window.max_credits is None:
                max_text = ""
            else:
                max_text = str(window.max_credits)
            rows.append({
                "window_id": str(window.window_id),
                "term_id": str(window.term_id),
                "opens_at": window.opens_at.strftime(TIME_FORMAT),
                "closes_at": window.closes_at.strftime(TIME_FORMAT),
                "min_earned_credits": str(window.min_credits),
                "max_earned_credits": max_text,
            })
        write_rows(self.data_dir, "registration_windows.csv", WINDOW_COLUMNS, rows)


# ================= small helpers =================


def count_earned_credits(data_dir: str, student_id: int) -> int:
    """Credit hours of the courses the student passed (any grade above F). Each course counts once."""
    try:
        credit_hours = {}
        for row in read_rows(data_dir, "courses.csv"):
            credit_hours[int(row["course_id"])] = int(row["credit_hours"])

        passed_courses = set()
        for row in read_rows(data_dir, "completed_courses.csv"):
            if int(row["student_id"]) != student_id:
                continue
            grade = row["grade"].strip().upper()
            if GRADE_POINTS.get(grade, 0) > 0:
                passed_courses.add(int(row["course_id"]))

        total = 0
        for course_id in passed_courses:
            total = total + credit_hours[course_id]
        return total
    except (KeyError, ValueError, AttributeError) as error:
        raise DataSourceError("Could not count the earned credits") from error


def windows_overlap(first: RegistrationWindow, second: RegistrationWindow) -> bool:
    """True when both windows are open at the same time for some of the same students."""
    same_time = first.opens_at <= second.closes_at and second.opens_at <= first.closes_at
    same_students = first.min_credits <= second.highest_credits() and second.min_credits <= first.highest_credits()
    return same_time and same_students


def next_window_id(windows: List[RegistrationWindow]) -> int:
    biggest = 0
    for window in windows:
        if window.window_id > biggest:
            biggest = window.window_id
    return biggest + 1


def read_date(text: str) -> date:
    return datetime.strptime(text.strip(), DATE_FORMAT).date()


def parse_date_or_refuse(text: str, field: str) -> date:
    try:
        return read_date(text or "")
    except ValueError:
        raise TermSetupError("Enter the " + field + " as YYYY-MM-DD.") from None


def parse_time_or_refuse(text: str, field: str) -> datetime:
    # The browser's date-time box sends "2027-01-03T09:00", so the "T" becomes a space.
    text = (text or "").strip().replace("T", " ")
    try:
        return datetime.strptime(text, TIME_FORMAT)
    except ValueError:
        raise TermSetupError("Enter the " + field + " as YYYY-MM-DD HH:MM.") from None


def parse_credits_or_refuse(text: str, field: str) -> Optional[int]:
    """An empty box means "not given" (None). Otherwise it must be a whole number of 0 or more."""
    text = (text or "").strip()
    if text == "":
        return None
    if not text.isdigit():
        raise TermSetupError("The " + field + " must be a whole number of 0 or more.")
    return int(text)


def show_time(moment: datetime) -> str:
    return moment.strftime(TIME_FORMAT)
