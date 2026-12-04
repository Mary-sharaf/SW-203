# Academic Course & Schedule Planner

CSAI 203 - Introduction to Software Engineering, Fall 2026.

## Team

| Member | ID |
|---|---|
| Amr Rafat | 202400417 |
| Beshoy Nader | 202401658 |
| Kirolus Abd Nabil | 202402088 |
| Mariam Sharafeldin | 202401035 |

## Description

A web application where students view course offerings, check prerequisites, build a
conflict-free semester schedule and estimate their GPA. Schedules are planning artifacts and
are not official registrations.

Built with Python Flask, using the Model-View-Controller (MVC) pattern and CSV files as the
data store.

## Repository structure

```
docs/         Submitted documents (SRS, Design, reports)
src/          Source code
  app.py        Application entry point
  models/       Model: CSV data access and business rules
  views/        View: HTML templates and static files
  controllers/  Controller: Flask routes
  data/         CSV data files (see src/data/README.md)
tests/        Automated tests (pytest)
deployment/   Setup and run instructions
```

## Setup and run

```
pip install -r requirements.txt
python src/app.py
```

Then open http://127.0.0.1:5000. Run the tests with `python -m pytest`.
More detail is in [deployment/README.md](deployment/README.md).

## Documents

- [Phase 2: Software Requirements Specification](docs/phase_2.pdf)
- [Phase 3: Design Document](docs/Phase3%20Design%20Document.pdf)
- [Phase 4: Member 1 traceability](docs/phase4/Member1_Traceability.md)
- [Phase 5: Member 3 traceability](docs/phase5/Member3_Traceability.md)
