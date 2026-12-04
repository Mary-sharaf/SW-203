# Phase 5 Traceability: Member 3

**Module:** Schedule Management & Validation
**Branch:** `member3`

Each Member 3 feature is traced to the Phase 2 SRS and the Phase 3 design. All five
requirements are implemented and tested.

## 1. Status summary

| FR | Requirement | SRS page | Use case | Status | Route | Automated tests |
|---|---|---|---|---|---|---|
| FR-10 | Review Validation Summary | 13 | UC-10 | **Completed** | `GET /schedule/manage` | 15 (`test_schedule_validation.py`) + page tests |
| FR-11 | Save Proposed Schedule | 13-14 | UC-11 | **Completed** | `POST /schedule/save` | in `test_schedule_management.py` |
| FR-13 | Clear Schedule Plan | 14 | UC-13 | **Completed** | `POST /schedule/clear` | in `test_schedule_management.py` |
| FR-09 | Review Conflict Results | 12-13 | UC-09 | **Completed** | `GET /schedule/manage` (Conflict results panel) | page tests + `test_conflict_detector.py` |
| FR-12 | Load Saved Schedule | 14 | UC-12 | **Completed** | `POST /schedule/load` | in `test_schedule_management.py` |

Tests: `test_conflict_detector.py` (17), `test_schedule_validation.py` (15) and
`test_schedule_management.py` (43), 75 in total. With the 216 existing tests the total is 291,
all passing (`python -m pytest`).

## 2. Design of the module (MVC)

| Layer | Files |
|---|---|
| Model | `conflict_detector.py` (`ConflictDetector`: FR-04 rule used by FR-09 and FR-10), `schedule_validation_service.py` (`ScheduleValidationService`, `ValidationSummary`), `schedule_repository.py` (`ScheduleRepository`: `draft_schedules.csv`, `draft_schedule_items.csv`), `schedule_service.py` (`ScheduleService`: save and load rules) |
| View | `schedule/manage.html` (workspace, validation summary, conflict results, buttons), `schedule/clear_confirm.html` |
| Controller | `schedule_management_controller.py` (`show_schedule_page`, `save_schedule`, `load_schedule`, `clear_schedule`, `update_workspace`), `workspace.py` (the per-term workspace kept in the session) |

New permissions (STUDENT only, scope OWN): `schedule/view` (12), `schedule/save` (13),
`schedule/load` (14), `schedule/clear` (15). Every action therefore returns 401 when nobody
is signed in and 403 for any other role (FR-19).

## 3. Requirements and how they are met

### FR-10 Review Validation Summary (UC-10)

| SRS statement | Verified by |
|---|---|
| Status is "No issues detected" or "Has warnings" (AC-10.1, AC-10.2) | `test_clean_plan_has_no_issues`, `test_time_conflict_gives_a_warning_for_both_sections`, `test_full_section_gives_a_warning`, `test_unmet_prerequisite_names_the_missing_course` |
| Each issue names the affected course or section | `test_time_conflict_gives_a_warning_for_both_sections`, `test_unmet_prerequisite_names_the_missing_course` |
| "No issues detected" only when every check completed without a warning (GR-1) | `test_unrecorded_capacity_is_incomplete_data_never_clean`, `test_unrecorded_meeting_time_is_incomplete_data`, `test_undetermined_prerequisite_is_a_warning`, `test_empty_plan_is_not_reported_as_clean` |
| Removing the only issue refreshes the status (AC-10.3) | `test_removing_the_only_issue_refreshes_the_status` |
| Planning notice and data notice are shown (AC-10.4, GR-2) | `test_planning_notice_is_visible`, `test_incomplete_data_is_never_called_conflict_free` |
| Retrieval failure shows an error and no old results (GR-1) | `test_data_failure_shows_error_and_no_results`, `test_unreadable_data_raises_instead_of_returning_a_result` |
| Read-only (GR-3) | `test_validation_changes_no_stored_data` |
| NFR-05: 95 of 100 validations within 2.0 s | `test_validation_is_fast_enough` |

The summary combines prerequisites (FR-02, `PrerequisiteService`), time conflicts (FR-04),
full sections, unrecorded capacity or status, and sections that are no longer offered.

### FR-09 Review Conflict Results (UC-09)

| SRS statement | Verified by |
|---|---|
| Each conflicting pair shows both identifiers, the day and the overlap (AC-09.1) | `test_overlap_gives_conflict_with_interval`, `test_page_shows_status_and_warnings_for_a_conflicting_plan` |
| Back-to-back and different-day meetings are not conflicts (AC-09.2) | `test_back_to_back_is_not_a_conflict`, `test_different_days_are_not_a_conflict`, `test_back_to_back_sections_have_no_conflict` |
| Missing time data gives an incomplete status, never conflict-free (AC-09.3) | `test_missing_or_invalid_time_is_incomplete_never_conflict_free` (7 cases), `test_incomplete_data_is_never_called_conflict_free` |
| Results refresh when a section is removed (AC-09.4) | `test_removing_the_only_issue_refreshes_the_status` |
| Fewer than two sections: "nothing to compare" | `test_fewer_than_two_sections_is_nothing_to_compare`, `test_single_section_is_nothing_to_compare` |

The conflict rule is `same day AND start1 < end2 AND start2 < end1`
(`conflict_detector.py`). FR-09 only presents the FR-04 result.

### FR-11 Save Proposed Schedule (UC-11)

| SRS / design statement | Verified by |
|---|---|
| Stores the student's section IDs and confirms with a timestamp | `test_save_stores_the_sections_and_confirms_with_time` |
| Empty workspace: save cancelled and the student is prompted (400) | `test_save_empty_workspace_is_refused` |
| A plan with warnings may be saved | `test_plan_with_warnings_can_be_saved` |
| One saved schedule per student and term; saving replaces it | `test_saving_again_replaces_the_saved_schedule`, `test_each_student_and_term_has_its_own_saved_schedule` |
| Every section must exist and belong to the term | `test_save_refuses_a_section_of_another_term`, `test_save_refuses_an_unknown_section` |
| A failed save shows an error, never success, and the old schedule is unchanged | `test_failed_save_shows_error_and_keeps_the_old_schedule`, `test_failed_first_write_shows_error` |
| Only the two saved-schedule files change (GR-3) | `test_save_changes_no_catalog_or_history_data` |

### FR-12 Load Saved Schedule (UC-12)

| SRS / design statement | Verified by |
|---|---|
| Fetches the saved sections and shows the grid with current warnings (checks run again) | `test_load_puts_the_saved_schedule_into_the_workspace`, `test_load_runs_the_checks_again_and_warns_about_a_removed_section` |
| No saved schedule: empty workspace and a notice | `test_load_without_a_saved_schedule_shows_an_empty_workspace` |
| A saved section removed from the offerings: the student is alerted | `test_load_runs_the_checks_again_and_warns_about_a_removed_section` |
| Retrieval failure: error, nothing shown as loaded | `test_load_failure_is_an_error_and_the_workspace_stays` |
| A student can never load another student's schedule | `test_a_student_never_loads_another_students_schedule` |

### FR-13 Clear Schedule Plan (UC-13)

| SRS statement | Verified by |
|---|---|
| Asks for confirmation before clearing | `test_clear_asks_for_confirmation_first` |
| After confirmation the grid is emptied and the credit total returns to zero | `test_confirmed_clear_empties_the_workspace_and_resets_the_total` |
| Cancelling leaves the workspace unchanged | `test_cancelled_clear_leaves_the_workspace_unchanged` |
| Clear empties only the workspace and never deletes the saved schedule (Design, Wireframe 4) | `test_clear_never_deletes_the_saved_schedule`, `test_clear_only_affects_the_chosen_term` |
| Precondition: the workspace holds at least one section | `test_clear_on_an_empty_workspace_is_refused` |

## 4. Team decisions and open points

- **Storage:** the repository uses CSV files like the rest of the project (README), with the
  Design tables `DraftSchedules` and `DraftScheduleItems` as column layout. The files are
  created on the first save and are not committed (`.gitignore`).
- **Warnings and saving:** a plan with warnings can be saved. The status is not stored; it is
  recalculated on every load (Design 4.4.2). This settles the open point in SRS FR-03.
- **Workspace:** the workspace is a per-term list of section IDs in the student's session
  (`controllers/workspace.py`). The "Choose sections" form on the page is a stand-in until the
  Schedule Builder (FR-03, FR-07) is merged; the builder should read and write the workspace
  through `get_workspace`, `set_workspace` and `clear_workspace`.
- **Conflict detector:** `conflict_detector.py` implements the FR-04 rule because FR-09 and
  FR-10 need it. If the FR-04 owner adds their own detector, keep one of the two and point
  `schedule_validation_service.py` at it.
- **Credit total:** the page shows a total (each distinct course once) so FR-13 can reset it.
  FR-08 remains the owner of the credit-hour requirement.
- **No delete function:** Phase 2 defines no way to delete a saved schedule (Design open issue).
