"""Provide an isolated import-time configuration for the ASGI entrypoint."""

import os
import tempfile
from pathlib import Path

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("SECRET_KEY", "test-import-secret-key-with-more-than-32-bytes")
test_database = Path(tempfile.gettempdir()) / "jhonreal-cashbook-import-test.db"
os.environ.setdefault("DATABASE_URL", f"sqlite:///{test_database.as_posix()}")
