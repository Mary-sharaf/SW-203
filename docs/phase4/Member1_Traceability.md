# Phase 4 Traceability: Member 1

**Module:** Course & Academic Information
**Member:** Beshoy Nader (202401658)
**Branches:** `member1-course-module`, `member1-fr01-course-offerings`,
`member1-fr06-section-details`, `member1-fr02-prerequisites`, `member1-fr05-gpa`

This section traces each Member 1 feature back to its functional requirement in the Phase 2 SRS
and to the Phase 3 design. It shows which features are complete in Phase 4 and which are
scheduled for Phase 5.

## 1. Status summary

| FR | Requirement | SRS page | Use case | Phase 4 status | Route | Automated tests |
|---|---|---|---|---|---|---|
| FR-01 | View Course Offerings | 6 | UC-01 | **Completed** | `/courses` | 32 |
| FR-06 | View Course/Section Details | 10 | UC-06 | **Completed** | `/sections/<id>` | 21 |
| FR-02 | Verify Course Prerequisites | 7 | UC-02 | **Completed** | `/prerequisites` | 40 |
| FR-05 | Calculate GPA | 9 | UC-05 | **Completed** | `/gpa` | 23 |
| FR-16 | Degree Progress Tracking & Degree Audit | 14 | - | Scheduled for Phase 5 | - | - |

The shared project structure and sample data have 21 more tests (`tests/test_app.py`,
`tests/test_seed_data.py`). Total: 137 tests, all passing (`python -m pytest`).

## 2. FR-01: View Course Offerings

**Design trace:** Sequence Diagram 1 (Figure 3), Wireframe 1 (Figure 9), classes
CourseOfferingsView, CourseController and CourseModel (Design Section 4.1.2).

| MVC layer | Implementation |
|---|---|
| Model | `src/models/course_model.py`: `CourseModel.list_terms`, `get_offerings` (courses with non-cancelled sections in the term, sorted by code), `filter_offerings` (partial, case-insensitive match on code or name) |
| View | `src/views/templates/courses/offerings.html`, shared macros in `courses/_macros.html` |
| Controller | `src/controllers/course_controller.py`: `offerings()` validates the semester and the search text, then selects the message |

| Acceptance criterion | Verified by |
|---|---|
| AC-01.1 Only the selected semester's courses are shown | `test_offerings_are_limited_to_the_selected_term_and_sorted_by_code`, `test_selected_semester_lists_its_courses_and_sections` |
| AC-01.2 Code, name, credit hours; section times, capacity, status or "not available" | `test_offering_shows_course_and_section_details`, `test_unrecorded_values_are_shown_as_not_available`, `test_capacity_and_enrollment_are_shown_independently` |
| AC-01.3 Filter by code returns only matches; no match gives "no matching courses" | `test_filter_matches_code_or_name_case_insensitively`, `test_keyword_filter_shows_only_matching_courses`, `test_keyword_without_match_shows_no_matching_courses` |
| AC-01.4 No semester gives a "select a semester" prompt | `test_page_without_semester_prompts_to_select_one`, `test_unknown_semester_asks_for_a_valid_one` |
| AC-01.5 Invalid filter gives a validation message and keeps the view | `test_invalid_keyword_shows_validation_message`, `test_too_long_keyword_shows_validation_message`, `test_keyword_ending_with_newline_is_rejected` |
| AC-01.6 Unrecorded semester gives a notice; data failure gives an error, no stale data | `test_semester_without_offerings_shows_notice`, `test_data_failure_shows_error_with_retry_and_no_data`, `test_data_file_with_missing_column_shows_error_page` |
| GR-1 No default values for missing data | `test_unrecorded_values_stay_empty_instead_of_defaults`, `test_malformed_data_raises_data_source_error` |
| GR-3 Read-only | `test_viewing_offerings_does_not_change_data_files` |

## 3. FR-06: View Course/Section Details

**Design trace:** the "Details" action of Wireframe 1 (Figure 9). UC-06 extends UC-01.
CourseController and CourseModel are reused.

| MVC layer | Implementation |
|---|---|
| Model | `CourseModel.get_section_details` returns the course, term, section, meeting times and prerequisites of one section |
| View | `src/views/templates/courses/section_details.html`; a "Details" link per section in `offerings.html` |
| Controller | `course_controller.section_details()` validates the id and builds the link back to the same results |

| Acceptance criterion | Verified by |
|---|---|
| AC-06.1 Selecting section S shows S's details | `test_details_belong_to_the_selected_section`, `test_details_page_shows_course_section_and_prerequisites` |
| AC-06.2 Unrecorded fields are marked unavailable | `test_unrecorded_section_values_stay_empty`, `test_details_page_marks_unrecorded_values`, `test_unrecorded_minimum_grade_shows_not_available` |
| AC-06.3 Opening details changes nothing | `test_viewing_details_does_not_change_data_files` |
| Unknown or stale id gives an error and a way back | `test_unknown_or_invalid_section_shows_error_with_link_back`, `test_back_link_returns_to_the_same_results` |
| Missing prerequisite data is never shown as "no prerequisites" (GR-1) | `test_prerequisite_missing_from_catalog_is_kept_with_unknown_code`, `test_missing_prerequisite_file_raises_data_source_error` |

## 4. FR-02: Verify Course Prerequisites

**Design trace:** PrerequisiteService (Design Sections 4.1.2 and 4.1.4), which Sequence
Diagram 3 (Figure 5) also calls during schedule creation.

| MVC layer | Implementation |
|---|---|
| Model | `src/models/prerequisite_service.py`: `PrerequisiteService.check(student_id, course_code)` returns one status (satisfied, not satisfied, cannot be determined), a status per prerequisite and the unmet list. It uses `history_model.py` (completed courses) and `grade_scale.py` (4.0 scale) |
| View | `src/views/templates/prerequisites/check.html` shows the status as a symbol and a word, the per-prerequisite table and the data notice |
| Controller | `src/controllers/prerequisite_controller.py`: `check_page()` validates the course code and finds the current student |

| Acceptance criterion | Verified by |
|---|---|
| AC-02.1 Both prerequisites met gives "satisfied" with both listed as met | `test_all_prerequisites_met_is_satisfied`, `test_satisfied_result_lists_met_prerequisites` |
| AC-02.2 One missing gives "not satisfied" with the missing one listed | `test_one_missing_prerequisite_is_not_satisfied`, `test_grade_below_minimum_is_not_satisfied`, `test_not_satisfied_result_lists_unmet_prerequisites` |
| AC-02.3 No prerequisites gives "satisfied" | `test_course_without_prerequisites_is_satisfied`, `test_course_without_prerequisites_says_none_required` |
| AC-02.4 No history or an undefined rule gives "cannot be determined" | `test_student_without_history_cannot_be_determined`, `test_unrecorded_minimum_grade_cannot_be_determined`, `test_prerequisite_missing_from_catalog_cannot_be_determined`, `test_minimum_grade_not_on_the_scale_cannot_be_determined`, `test_conflicting_duplicate_rules_cannot_be_determined` |
| AC-02.5 Read-only | `test_checking_prerequisites_does_not_change_data_files` |
| AC-02.6 Data failure gives an error and no result | `test_missing_history_file_raises_data_source_error`, `test_data_failure_shows_error_and_no_result` |

**For other modules:** FR-03 (Member 2) and FR-10 (Member 3) can call `PrerequisiteService.check`
directly.

## 5. FR-05: Calculate GPA

**Design trace:** Sequence Diagram 2 (Figure 4), Wireframes 5 and 6 (Figures 13 and 14),
classes GpaView, GpaController and GpaModel.

| MVC layer | Implementation |
|---|---|
| Model | `src/models/gpa_model.py`: `GpaModel.calculate` validates every record, keeps the latest attempt of a repeated course, and applies GPA = sum(grade points x credits) / sum(credits). `weighted_gpa` and `round_gpa` hold the formula and the rounding |
| View | `src/views/templates/gpa/estimate.html` shows the GPA, the calculation, the included and excluded courses and the estimate notice; Wireframe 6 is the invalid-record state |
| Controller | `src/controllers/gpa_controller.py`: `estimate()` finds the current student and passes the result to the view |

| SRS test case or criterion | Verified by |
|---|---|
| T1-T4 and AC-05.1 Formula and rounding (3.125 shows as 3.13) | `test_weighted_gpa_matches_srs_test_cases`, `test_gpa_of_student_with_history`, `test_gpa_rounds_half_up` |
| T5 No eligible courses, no division by zero | `test_no_entries_gives_no_gpa_without_dividing_by_zero`, `test_student_without_history_gets_message_and_no_gpa` |
| T6 Credit hours of 0 or not a number gives no GPA | `test_invalid_record_gives_no_gpa_and_names_the_record` |
| T7 Grade not on the scale gives no GPA | `test_invalid_record_gives_no_gpa_and_names_the_record`, `test_gpa_page_lists_invalid_records_without_a_gpa` |
| AC-05.2 Excluded courses do not count | `test_repeated_course_counts_only_the_latest_attempt` |
| AC-05.3 Read-only | `test_calculating_gpa_does_not_change_data_files` |
| AC-05.4 The estimate notice appears with the result | `test_gpa_page_shows_estimate_courses_and_notice` |

## 6. Shared components

| Component | Purpose | Used by |
|---|---|---|
| `src/models/csv_store.py` | Reads CSV files. Raises `DataSourceError` for a missing file or invalid value (GR-1) | All Member 1 models; available to the team |
| `src/controllers/current_student.py` | Returns the signed-in student from `session["user_id"]` | FR-02, FR-05; FR-19 (Member 4) sets the session |
| `src/views/templates/base.html` | Shared layout, navigation and the planning notice (GR-2) | All pages |
| `src/data/*.csv` | Sample data with built-in edge cases (see `src/data/README.md`) | All modules |

## 7. Changes from the design and team decisions

1. **Technology.** The SRS (Sections 2.1 and 3.5.3) and the Design (Section 3.3) name Node.js and
   PostgreSQL. The team implemented the system in Python Flask with CSV files, which Design
   Section 4.4.2 allows. The MVC structure is unchanged.
2. **Tables to files.** Design table to CSV file: AcademicTerms to `terms.csv`, Courses to
   `courses.csv`, CourseSections to `sections.csv`, MeetingTimes to `meeting_times.csv`,
   Prerequisites to `prerequisites.csv`, completed-course history (Enrollments) to
   `completed_courses.csv`. Column names follow the data dictionary.
3. **Classes added beyond the design class diagram:** `HistoryModel` (reads the completed-course
   history), `grade_scale` (shared 4.0 scale), `csv_store` (file access),
   `PrerequisiteController` with its view (a page for UC-02 on its own) and the section details
   view (FR-06).
4. **Rules the SRS left to team agreement**, documented in `src/data/README.md`:
   - A course requires all of its listed prerequisites.
   - A prerequisite is met when the best grade is at or above the minimum grade.
   - A student with no history gets "cannot be determined".
   - For the GPA, only the latest attempt of a repeated course counts.
   - The GPA is rounded half-up to 2 decimal places.
5. **Sign-in.** Until FR-19 (Member 4) is merged, a local run uses sample student 1001
   (`PLANNER_DEMO_STUDENT_ID`). The fallback is off by default and is marked for removal.

## 8. Scheduled for Phase 5

| Item | Reason |
|---|---|
| FR-16 Degree Progress Tracking & Degree Audit | Needs program and requirement-group data (Design tables Programs and requirement groups) and PDF export, which is shared with FR-14 (Member 4) |
| NFR-01 Course Search Performance test (100 timed searches of FR-01) | Will be measured on the final environment with the Phase 5 testing work |

## 9. How to verify

```
pip install -r requirements.txt
python -m pytest            # 137 tests pass
python src/app.py           # open http://127.0.0.1:5000
```

Pages: `/courses`, then the "Details" link on any section, then "Check my prerequisites",
then "GPA Estimate" in the navigation bar.
