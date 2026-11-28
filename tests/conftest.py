"""Fixtures compartilhadas: API apontando para um banco SQLite temporário já populado pelo seed."""

import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

import database  # noqa: E402
import models  # noqa: E402,F401  (registra as tabelas no Base)
import seed  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from main import app  # noqa: E402


@pytest.fixture(scope="session")
def itens_ficticios() -> list[dict]:
    return seed.carregar_itens()


@pytest.fixture(scope="session")
def client(tmp_path_factory, itens_ficticios):
    """TestClient com banco isolado (não toca no backend/gfer.db de quem roda os testes)."""
    db_path = tmp_path_factory.mktemp("db") / "gfer_teste.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    database.Base.metadata.create_all(bind=engine)
    with TestingSession() as db:
        seed.popular_banco(db, itens_ficticios)

    def _get_db_teste():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[database.get_db] = _get_db_teste
    # Sem "with": não dispara o lifespan (init_db) no banco real.
    yield TestClient(app)
    app.dependency_overrides.clear()
    engine.dispose()
