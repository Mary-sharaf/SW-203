# Phase 4 Traceability: Member 4

**Module:** System & Student Management
**Member:** Kirolus Abd Nabil (202402088)
**Branch:** `member4-fr19-rbac`

This section traces each Member 4 feature back to its functional requirement in the Phase 2 SRS
and to the Phase 3 design. All three Phase 4 requirements of Member 4 are complete.

## 1. Status summary

| FR | Requirement | SRS page | Use case | Phase 4 status | Routes | Automated tests |
|---|---|---|---|---|---|---|
| FR-19 | Role-Based Access Control & Permission Management | 15 | UC-19 | **Completed** | `/login`, `/logout`, `/admin/access` | 37 |
| FR-20 | Academic Term & Registration Window Management | 15 | UC-20 | **Completed** | `/admin/terms`, `/registration` | 30 |
| FR-14 | Export Schedule Plan | 14 | UC-14 | **Completed** | `/schedule/export`, `/schedule/export/pdf` | 12 |
| FR-15 | Reset Student History | 14 | UC-15 | Scheduled for Phase 5 | - | - |
| FR-18 | Notification / Alert Management | 15 | UC-18 | Scheduled for Phase 5 | - | - |

Tests: `tests/test_auth.py` (19), `tests/test_access_control.py` (18), `tests/test_terms.py` (30)
and `tests/test_schedule_export.py` (12), 79 in total. With the 137 existing tests the total is
216, all passing (`python -m pytest`).

## 2. Roles and what each one may do

Every protected page checks the signed-in user's role. Anything not listed is denied.

| Role | Test account | Permissions (resource / action / scope) |
|---|---|---|
| Student | `student1001@planner.test` | courses/view (ALL), prerequisites/check (OWN), gpa/view (OWN), registration/check (OWN), schedule/export (OWN) |
| Academic Advisor | `advisor2001@planner.test` | courses/view (ALL), prerequisites/check (ADVISEES), gpa/view (ADVISEES) |
| Instructor | `instructor4001@planner.test` | courses/view (ALL) |
| Department Chair | `chair3001@planner.test` | courses/view (ALL), terms/manage (DEPARTMENT) |
| System Administrator | `admin9001@planner.test` | courses/view (ALL), access_control/manage (ALL), terms/manage (ALL), audit_log/view (ALL) |

The administrator can change this table on the Access Control page.

## 3. FR-19: Role-Based Access Control & Permission Management

**SRS (page 15):** every protected action is checked against the role's permissions (per action,
with scope own, advisees, department or all) and is denied by default. Unauthenticated requests
receive HTTP 401, authenticated but unauthorized requests receive HTTP 403. The System
Administrator manages the role-permission mappings; invalid mappings are rejected, and every
mapping change and every denied access is recorded in the audit log.

**Design trace:** the Auth/RBAC cross-cutting module (Design Sections 3.1 and 3.2, Figure 1);
tables Users, Roles, Permissions, RolePermissions and AuditLogs (Design Section 4.4.3).

| MVC layer | Implementation |
|---|---|
| Model | `user_model.py`: `UserModel.check_email_and_password`, `find_user_by_id`. `access_control_model.py`: `get_all_roles`, `get_all_permissions`, `get_role_permissions`, `find_allowed_scope`, `give_permission_to_role`, `take_permission_from_role`. `audit_log_model.py`: `AuditLogModel.add_entry` |
| View | `auth/login.html`, `auth/access_error.html` (401 / 403 / 500), `access/manage.html`; name and "Sign out" in `base.html` |
| Controller | `auth.py`: `get_signed_in_user`, `@permission_required(resource, action)`, `save_audit_entry`. `auth_controller.py`: `sign_in`, `sign_out`. `access_controller.py`: `show_access_control_page`, `give_permission`, `take_permission` |

| SRS statement (FR-19, UC-19, NFR-02) | Verified by |
|---|---|
| Unauthenticated request gets HTTP 401 | `test_unauthenticated_request_gets_401`, `test_page_requires_sign_in`, `test_session_of_unknown_user_counts_as_signed_out` |
| Unauthorized request gets HTTP 403, without data leakage | `test_role_without_permission_gets_403_and_is_audited`, `test_non_admin_gets_403` |
| Every protected action is denied by default | `test_nothing_is_granted_by_default` |
| Permissions are checked per action with a scope | `test_seed_mappings_load`, `test_allowed_role_gets_its_scope` |
| The administrator manages mappings (UC-19 normal flow) | `test_admin_sees_mappings`, `test_add_and_remove_mapping`, `test_grant_from_page_is_saved_and_audited`, `test_remove_from_page_is_saved_and_audited` |
| Invalid mappings are rejected with a message (UC-19, 3a) | `test_invalid_mapping_is_rejected`, `test_removing_missing_mapping_is_rejected`, `test_invalid_grant_shows_reason_and_changes_nothing` |
| A non-administrator is denied (UC-19, 1a) | `test_non_admin_gets_403`, `test_access_link_shown_to_admin_only` |
| Every mapping change and every denial is audited | `test_grant_from_page_is_saved_and_audited`, `test_remove_from_page_is_saved_and_audited`, `test_role_without_permission_gets_403_and_is_audited` |
| Passwords are stored only as salted hashes (NFR-02) | `test_passwords_are_stored_only_as_hashes` |
| Sign-in, sign-out, only ACTIVE accounts | `test_correct_password_signs_in`, `test_wrong_credentials_are_refused`, `test_inactive_account_cannot_sign_in`, `test_logout_clears_session` |
| Sign-in sets `session["user_id"]`, used by FR-02 and FR-05 | `test_login_sets_session_user_id_as_int`, `test_signed_in_student_sees_own_gpa` |
| After sign-in the user is only sent to a page on this site | `test_login_redirects_to_safe_next_only` |
| Fails safe when the permission data cannot be read | `test_unreadable_permissions_fail_safe` |
| The last "manage access" mapping cannot be removed | `test_last_manage_access_mapping_cannot_be_removed` |

## 4. FR-20: Academic Term & Registration Window Management

**SRS (page 15):** term dates and the add/drop deadline are maintained; registration windows have
open and close times and earned-credit ranges; date order and overlaps are validated; windows
open and close by server time; students outside the window or the credit range are blocked;
on failure the system fails safe.

**Design trace:** tables Terms and RegistrationWindows (Design Section 4.4.3); protected by the
Auth/RBAC module with the permission `terms/manage`.

| MVC layer | Implementation |
|---|---|
| Model | `term_model.py`: `TermModel.get_all_terms`, `change_term_dates`, `get_registration_windows`, `add_registration_window`, `remove_registration_window`, `check_registration`; `count_earned_credits`; `windows_overlap` |
| View | `terms/manage.html` (term dates, windows, add-window form), `terms/registration.html` (the student's status per term) |
| Controller | `term_controller.py`: `show_term_settings_page`, `change_term_dates`, `add_registration_window`, `remove_registration_window` (all `terms/manage`), `show_my_registration_status` (`registration/check`) |

| SRS statement (FR-20, UC-20) | Verified by |
|---|---|
| Term start date before end date; add/drop deadline inside the term | `test_invalid_term_dates_are_refused`, `test_bad_term_dates_from_page_show_reason` |
| Terms may not overlap | `test_invalid_term_dates_are_refused` (overlap case) |
| Valid dates are saved without changing other columns | `test_valid_term_dates_are_saved` |
| A window opens before it closes and closes by the add/drop deadline | `test_invalid_window_is_refused` |
| Earned-credit range is valid (min not above max, whole numbers) | `test_invalid_window_is_refused` |
| Windows for the same students may not overlap | `test_invalid_window_is_refused`, `test_window_for_other_students_at_the_same_time_is_accepted` |
| Open/closed is decided by server time | `test_before_the_window_opens_is_blocked`, `test_after_the_window_closes_is_blocked`, `test_open_window_and_enough_credits_allows_registration` |
| Student outside the credit range is blocked, with the reason | `test_too_few_credits_is_blocked`, `test_student_with_few_credits_is_told_why` |
| Term with no window is closed | `test_term_without_windows_is_blocked` |
| Earned credits count passed courses once | `test_earned_credits_count_passed_courses_only` |
| Fail safe when the data cannot be read | `test_unreadable_windows_block_registration` |
| Only administrators and chairs manage terms (401/403) | `test_term_settings_need_sign_in`, `test_term_settings_are_denied_to_other_roles`, `test_admin_and_chair_open_term_settings` |
| Every change is audited | `test_window_added_from_page_is_saved_and_audited`, `test_term_dates_change_is_audited`, `test_window_removed_from_page_is_audited` |

## 5. FR-14: Export Schedule Plan

**SRS (page 14):** the student exports the schedule as a PDF; export is disabled when the schedule
is empty; an error message is shown if the PDF cannot be generated. NFR-04: 95 of 100 exports of
up to 6 sections finish within 1.5 seconds.

| MVC layer | Implementation |
|---|---|
| Model | `schedule_export_model.py`: `ScheduleExportModel.get_schedule_rows` (reuses Member 1's `CourseModel.get_section_details`), `make_schedule_pdf`, and a small built-in PDF writer (`write_pdf`), so no extra library is needed |
| View | `schedule/export.html`: the chosen sections, total credits, "Download PDF" (disabled when empty) and a section picker |
| Controller | `schedule_controller.py`: `show_export_page`, `download_schedule_pdf` (both `schedule/export`) |

| SRS statement (FR-14, UC-14, NFR-04) | Verified by |
|---|---|
| The PDF contains the student, term, courses, sections, meetings and total credits | `test_pdf_is_a_valid_file_with_the_schedule`, `test_schedule_rows_come_from_the_catalog` |
| A missing meeting time shows as "not available" (GR-1) | `test_missing_meeting_time_is_shown_as_not_available` |
| The PDF says it is not an official registration | `test_pdf_is_a_valid_file_with_the_schedule` |
| Export is disabled for an empty schedule | `test_empty_schedule_disables_export`, `test_empty_schedule_pdf_is_refused` |
| PDF failure shows an error message, never a broken file | `test_pdf_failure_shows_message` |
| The student downloads the file | `test_student_downloads_pdf` |
| Unknown section is refused | `test_unknown_section_is_refused` |
| Only students export their own schedule (401/403) | `test_export_needs_sign_in`, `test_export_is_denied_to_non_students` |
| Long schedules continue on a new page | `test_long_schedule_goes_onto_a_second_page` |
| NFR-04: 95 of 100 exports of 6 sections within 1.5 s | `test_export_is_fast_enough` |

## 6. Shared components

| Component | Purpose | Used by |
|---|---|---|
| `controllers/auth.py` | `get_signed_in_user()`, `@permission_required`, `save_audit_entry` | FR-19, FR-20, FR-14; available to every module |
| `models/csv_store.py` | Added `write_rows` (safe replace through a temporary file) and `append_row` | FR-19, FR-20 |
| `models/audit_log_model.py` | Append-only audit log | FR-19, FR-20; FR-17 and FR-18 later |
| `models/term_model.py` | `check_registration` and `count_earned_credits` | FR-20; any module that must block students outside their window |
| `/schedule/export?section=...` | Takes the section list in the address | FR-03 can link its workspace here |
| `src/data/users.csv` | One test account per role | All modules |

## 7. Changes from the design and team decisions

1. **Technology.** As for the whole team: Python Flask with CSV files instead of Node.js and
   PostgreSQL (Design Section 4.4.2 allows files). The MVC structure is unchanged.
2. **Tables to files.** Users, Roles, Permissions, RolePermissions, AuditLogs and
   RegistrationWindows each have a CSV file. The add/drop deadline is in
   `add_drop_deadlines.csv`, so Member 1's `terms.csv` columns stay unchanged.
3. **Audit log file.** Created on first write and not committed (`.gitignore`). Rows are only
   added, never changed.
4. **Session security.** The session cookie is `HttpOnly` and `SameSite=Lax`; a new session is
   started at every sign-in.
5. **Lock-out rule.** Removing the last mapping that allows managing access control is refused.
6. **Meaning of "registration" (FR-20).** The planner does not register students (SRS 1.2).
   The My Registration page tells each student whether they may register now and why not;
   other modules can call `check_registration` to block an action.
7. **Earned credits.** Credit hours of passed courses (any grade above F), each course once.
8. **Schedule source (FR-14).** The schedule workspace (FR-03) is not merged yet, so the export
   page has a simple section picker. FR-03 only needs to link to `/schedule/export` with its
   section ids.
9. **PDF.** Written by a small built-in writer (plain text, Helvetica, US Letter), so the project
   still needs only Flask and pytest.
10. **DEPARTMENT scope.** There is no department data yet, so a chair's DEPARTMENT scope currently
    covers all terms.

## 8. Open points for the team

| Item | Action |
|---|---|
| Demo student (1001) | Now that sign-in exists, remove `DEMO_STUDENT_ID` and update the tests that use it (team leader's plan) |
| Protect FR-02 and FR-05 pages | Add `@permission_required("prerequisites", "check")` and `("gpa", "view")` when the demo student is removed |
| Non-student opening student pages | `current_student.py` (Member 1) should accept only the STUDENT role |
| FR-03 workspace | Link the workspace to `/schedule/export?section=...` |

## 9. Scheduled for Phase 5

| Item | Reason |
|---|---|
| FR-15 Reset Student History | Phase 5 |
| FR-18 Notification / Alert Management | Phase 5 |
| NFR-02 TLS 1.3 and vulnerability scan | Run on the final environment with the Phase 5 testing work |

## 10. How to verify

```
pip install -r requirements.txt
python -m pytest            # 216 tests pass
python src/app.py           # open http://127.0.0.1:5000
```

Test accounts (sample data only): password is the role with the id, e.g.
`student1001@planner.test` / `Student-1001`, `chair3001@planner.test` / `Chair-3001`,
`admin9001@planner.test` / `Admin-9001`.

1. Open `/admin/access` without signing in: "Sign In Required" (401).
2. Sign in as the student: "My Registration" shows Spring 2027 open (21 earned credits).
   `/admin/access` and `/admin/terms` show "Access Denied" (403).
3. "Export Schedule": with no sections the button is disabled; tick sections, "Show schedule",
   then "Download PDF".
4. Sign in as student 1002: Spring 2027 is blocked (8 earned credits, window needs 15).
5. Sign in as the chair: "Terms" opens; "Access Control" is denied.
6. Sign in as the administrator: change term dates, add and remove a window, grant and remove a
   permission. Each change is listed in `src/data/audit_logs.csv`.
