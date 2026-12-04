"""Export a schedule plan as a PDF file (FR-14, UC-14, NFR-04).

The schedule is a list of section ids, for example [101, 108].
Until the schedule workspace (FR-03) is merged, the export page lets the student pick them.

The PDF is written by hand (plain text, built-in Helvetica font), so no extra library is needed.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import List

from models.course_model import CourseModel

MAX_NAME_LENGTH = 34  # longer course names are cut so they fit in their column


@dataclass
class ScheduleRow:
    course_code: str
    course_name: str
    section_number: str
    credit_hours: int
    term_name: str
    meetings: List[str]  # like "SUN 09:00-10:30"; empty when not recorded


class ScheduleExportError(Exception):
    """The schedule cannot be exported. The message tells the student why."""


class ScheduleExportModel:
    def __init__(self, data_dir: str) -> None:
        self.data_dir = data_dir

    def get_schedule_rows(self, section_ids: List[int]) -> List[ScheduleRow]:
        """Look up each chosen section in the catalog (Member 1's CourseModel)."""
        course_model = CourseModel(self.data_dir)
        rows = []

        for section_id in section_ids:
            details = course_model.get_section_details(section_id)
            if details is None:
                raise ScheduleExportError("Section " + str(section_id) + " does not exist.")

            meetings = []
            for meeting in details.section.meetings:
                if meeting.start_time and meeting.end_time:
                    meetings.append(meeting.day + " " + meeting.start_time + "-" + meeting.end_time)
                else:
                    meetings.append(meeting.day + " time not available")

            rows.append(ScheduleRow(
                course_code=details.code,
                course_name=details.name,
                section_number=details.section.section_number,
                credit_hours=details.credit_hours,
                term_name=details.term_name,
                meetings=meetings,
            ))

        rows.sort(key=lambda row: row.course_code)
        return rows


# ================= building the PDF =================


@dataclass
class PdfLine:
    """One line of text in the PDF. Each piece of text has its own x position (its column)."""
    size: int       # font size
    bold: bool
    texts: list     # list of (x position, text)


def make_schedule_pdf(student_name: str, rows: List[ScheduleRow], created_at: datetime) -> bytes:
    """Build the PDF of a schedule plan and return its bytes."""
    if len(rows) == 0:
        raise ScheduleExportError("The schedule is empty, so there is nothing to export.")

    term_names = sorted(set(row.term_name for row in rows))
    total_credits = 0
    for row in rows:
        total_credits = total_credits + row.credit_hours

    lines = [
        PdfLine(18, True, [(50, "Schedule Plan")]),
        PdfLine(11, False, [(50, "Student: " + student_name)]),
        PdfLine(11, False, [(50, "Term: " + ", ".join(term_names))]),
        PdfLine(11, False, [(50, "Created: " + created_at.strftime("%Y-%m-%d %H:%M"))]),
        PdfLine(10, False, [(50, "This plan is a planning artifact, not an official registration.")]),
        PdfLine(10, False, []),  # empty line
        PdfLine(10, True, [(50, "Course"), (115, "Name"), (330, "Section"), (380, "Credits"), (430, "Meetings")]),
    ]

    for row in rows:
        name = row.course_name
        if len(name) > MAX_NAME_LENGTH:
            name = name[:MAX_NAME_LENGTH - 3] + "..."

        meetings = row.meetings
        if len(meetings) == 0:
            meetings = ["not available"]

        # The first meeting goes on the course line; any other meetings go on their own lines below.
        lines.append(PdfLine(10, False, [
            (50, row.course_code),
            (115, name),
            (330, row.section_number),
            (380, str(row.credit_hours)),
            (430, meetings[0]),
        ]))
        for meeting in meetings[1:]:
            lines.append(PdfLine(10, False, [(430, meeting)]))

    lines.append(PdfLine(10, False, []))
    lines.append(PdfLine(11, True, [(50, "Total credit hours: " + str(total_credits))]))

    return write_pdf(lines)


# ================= a very small PDF writer =================
#
# A PDF file is a list of numbered "objects", then a table ("xref") that says where each
# object starts in the file. Our file has:
#   object 1: the catalog (the start of the document)
#   object 2: the list of pages
#   object 3: the normal font, object 4: the bold font
#   then for each page: one page object and one object with the page's text

PAGE_WIDTH = 612    # US Letter size, in points (72 points = 1 inch)
PAGE_HEIGHT = 792
TOP_Y = 742         # where the first line is written
BOTTOM_Y = 60       # below this, a new page starts
LINE_GAP = 6        # space between lines, added to the font size


def write_pdf(lines: List[PdfLine]) -> bytes:
    pages = split_into_pages(lines)

    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "",  # the page list: filled in below, once we know the page numbers
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
    ]

    page_object_numbers = []
    for page_lines in pages:
        text = page_text(page_lines)
        page_number = len(objects) + 1   # this page's object number
        text_number = page_number + 1    # the next object holds its text
        page_object_numbers.append(page_number)

        objects.append(
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 " + str(PAGE_WIDTH) + " " + str(PAGE_HEIGHT) + "] "
            "/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents " + str(text_number) + " 0 R >>"
        )
        objects.append("<< /Length " + str(len(text.encode("cp1252", errors="replace"))) + " >>\nstream\n" + text + "\nendstream")

    page_list = " ".join(str(number) + " 0 R" for number in page_object_numbers)
    objects[1] = "<< /Type /Pages /Kids [" + page_list + "] /Count " + str(len(pages)) + " >>"

    # Write the objects and remember where each one starts.
    output = b"%PDF-1.4\n"
    start_positions = []
    for number, body in enumerate(objects, start=1):
        start_positions.append(len(output))
        output += (str(number) + " 0 obj\n" + body + "\nendobj\n").encode("cp1252", errors="replace")

    # The xref table: the start position of every object, each written with 10 digits.
    xref_position = len(output)
    xref = "xref\n0 " + str(len(objects) + 1) + "\n0000000000 65535 f \n"
    for position in start_positions:
        xref += str(position).zfill(10) + " 00000 n \n"
    xref += "trailer\n<< /Size " + str(len(objects) + 1) + " /Root 1 0 R >>\n"
    xref += "startxref\n" + str(xref_position) + "\n%%EOF\n"

    return output + xref.encode("ascii")


def split_into_pages(lines: List[PdfLine]) -> List[List[PdfLine]]:
    pages = [[]]
    y = TOP_Y
    for line in lines:
        height = line.size + LINE_GAP
        if y - height < BOTTOM_Y:  # no room left: start a new page
            pages.append([])
            y = TOP_Y
        pages[-1].append(line)
        y = y - height
    return pages


def page_text(lines: List[PdfLine]) -> str:
    """The drawing commands for one page. "BT ... ET" writes one piece of text at (x, y)."""
    commands = []
    y = TOP_Y
    for line in lines:
        font = "/F2" if line.bold else "/F1"
        for x, text in line.texts:
            commands.append("BT " + font + " " + str(line.size) + " Tf " + str(x) + " " + str(y)
                            + " Td (" + escape_pdf_text(text) + ") Tj ET")
        y = y - (line.size + LINE_GAP)
    return "\n".join(commands)


def escape_pdf_text(text: str) -> str:
    """The characters \\ ( ) have a special meaning inside PDF text, so put a \\ before them."""
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
