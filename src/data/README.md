# Data files

The application stores its data in CSV files (Design Document, Section 4.4.2).
Each file has a header row. Column names follow the Phase 3 data dictionary.

## Format rules

- Dates use `YYYY-MM-DD`. Times use 24-hour `HH:MM`.
- Days use `SUN`, `MON`, `TUE`, `WED`, `THU` (the Sunday-Thursday week).
- An empty cell means the value is **not recorded**. The application shows it as
  "not available" and never replaces it with a default (SRS GR-1).
- To change columns, open a Pull Request so every team member sees the change.

## Files (owner: Member 1)

| File | Columns | Purpose |
|---|---|---|
| `terms.csv` | term_id, name, start_date, end_date, status | Academic terms. Status is COMPLETED, ACTIVE or PLANNED. |
| `courses.csv` | course_id, code, name, credit_hours | Course catalog. |
| `sections.csv` | section_id, course_id, term_id, section_number, max_capacity, enrolled_count, status | Course offerings per term. Status is OPEN, FULL or CANCELLED. |
| `meeting_times.csv` | meeting_id, section_id, day_of_week, start_time, end_time | Weekly time slots of a section. Used by conflict detection (FR-04). |
| `prerequisites.csv` | course_id, prerequisite_course_id, min_grade | A course requires **all** of its listed prerequisites, each at the minimum letter grade. |
| `completed_courses.csv` | student_id, course_id, term_id, grade | Completed-course history with letter grades. Used by FR-02 and FR-05. |

## Test cases built into the sample data

| Case | Where |
|---|---|
| Two sections of one course, one full | sections 101 (OPEN) and 102 (FULL) |
| Time conflict | sections 101 and 103 overlap on SUN 10:00-10:30 |
| Back-to-back classes (no conflict) | section 101 ends TUE 10:30, section 108 starts TUE 10:30 |
| Capacity not recorded | section 105 |
| Meeting time not recorded | section 106 |
| Cancelled section | section 107 |
| Term with no offerings | term 5 (Summer 2027) |
| Course with two prerequisites | CSAI202 (needs CSAI201 and MATH101), CSAI301 |
| Student with history | 1001 (prerequisites met for CSAI201) |
| Student with weak grades | 1002 (CSAI101 grade D, below the C needed for CSAI102) |
| Student with no history | 1003 (GPA cannot be calculated) |
