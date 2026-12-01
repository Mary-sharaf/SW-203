"""Application settings shared by all modules."""
import os
import secrets

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Folder that holds the CSV files used as the data store (Design 4.4.2).
DATA_DIR = os.environ.get("PLANNER_DATA_DIR", os.path.join(BASE_DIR, "data"))

# Read the session key from the environment so no secret is stored in the code.
# Without it, a random key is created on each start (sessions end on restart).
SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
