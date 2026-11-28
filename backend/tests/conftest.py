from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

from app.db import init_db
from app.main import app


@pytest.fixture()
def temp_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_file = tmp_path / "test_library.db"
    monkeypatch.setenv("CITEVAULT_DB_PATH", str(db_file))
    init_db(db_file)
    return db_file


@pytest.fixture()
def client(temp_db: Path) -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c
