# -*- coding: utf-8 -*-
"""Shared test bootstrap: isolate every test against a throwaway sqlite store."""
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("LEATHERTAN_DATA", str(tmp_path))
    monkeypatch.setenv("LAB_FRONTEND", str(ROOT / "frontend"))
    from db import ensure_db
    ensure_db()
    yield tmp_path
