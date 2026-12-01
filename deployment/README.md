# Deployment

## Run locally

1. Install Python 3.8 or newer.
2. From the repository root, install the dependencies:

   ```
   pip install -r requirements.txt
   ```

3. (Optional) Set a session key. Without it, a random key is generated on each start:

   ```
   set SECRET_KEY=<any long random string>      (Windows cmd)
   $env:SECRET_KEY="<any long random string>"   (PowerShell)
   ```

4. Start the application:

   ```
   python src/app.py
   ```

5. Open http://127.0.0.1:5000 in a browser.

Until sign-in (FR-19) is merged, `python src/app.py` acts as sample student 1001 from
`src/data/completed_courses.csv`. To try another student, set `PLANNER_DEMO_STUDENT_ID`
(for example `$env:PLANNER_DEMO_STUDENT_ID="1003"` for a student with no history).

## Run the tests

```
python -m pytest
```

Docker and CI/CD files will be added in Phase 5.
