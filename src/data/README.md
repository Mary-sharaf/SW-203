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

## Rules for prerequisites and grades (team decisions for SRS FR-02)

- Grades use the 4.0 scale: A 4.0, A- 3.7, B+ 3.3, B 3.0, B- 2.7, C+ 2.3, C 2.0,
  C- 1.7, D+ 1.3, D 1.0, F 0.0 (`src/models/grade_scale.py`). Any other grade is a data error.
- A prerequisite is met when the student's **best** grade in that course is at or above
  `min_grade`. A repeated course counts with its highest grade.
- A student with no rows in `completed_courses.csv` gets "cannot be determined", because the
  file cannot tell "no courses taken" from "history not entered" (SRS AC-02.4).
- An empty `min_grade`, or a prerequisite pointing to a course missing from `courses.csv`,
  makes that prerequisite "cannot be determined".

## Rules for the GPA estimate (team decisions for SRS FR-05)

- GPA = sum(grade points x credit hours) / sum(credit hours), using the scale above and the
  course's `credit_hours` from `courses.csv`.
- For a repeated course only the **latest** attempt (by term start date) counts. Earlier
  attempts are listed as "not included". (The prerequisite check uses the best grade instead,
  because it asks whether the student ever passed the course.)
- The displayed GPA is rounded half-up to 2 decimal places: 3.125 shows as 3.13.
- If any record has a grade off the scale, credit hours that are missing or not above 0, an
  unknown course or term, a course with no code or name, or the same course twice in one
  semester, no GPA is shown and those records are listed.
- Damage to a file's structure (a missing column, or an id that is not a whole number) is a
  data failure: the page shows an error with Retry and no result.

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
