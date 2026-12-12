from __future__ import annotations

import pytest

from core.db import db_session, init_db
from store.repository import Repository


@pytest.fixture()
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "studypilot-test.db"
    monkeypatch.setenv("STUDYPILOT_DB", str(path))
    init_db(path)
    return path


@pytest.fixture()
def repo(db_path):
    with db_session() as conn:
        yield Repository(conn)


@pytest.fixture()
def client(db_path):
    from fastapi.testclient import TestClient

    import main

    return TestClient(main.app)
