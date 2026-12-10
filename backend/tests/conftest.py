"""Pytest configuration forcing isolated SQLite database for fast unit tests."""

import os

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_findit.db"
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["UPLOAD_DIR"] = "./test_uploads"
