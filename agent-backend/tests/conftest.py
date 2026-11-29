"""Test process defaults.

The database engine is created on first import, so the URL has to be set
before any application module is imported.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

_DB_DIR = Path(tempfile.mkdtemp(prefix="armoriq-test-"))
os.environ["DATABASE_URL"] = f"sqlite:///{_DB_DIR / 'test.db'}"
