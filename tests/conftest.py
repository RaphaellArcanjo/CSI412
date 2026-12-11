"""Fixtures compartilhadas: API apontando para bancos SQLite temporários já populados pelo seed."""

import sys
from contextlib import contextmanager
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
def base_ficticia() -> dict[str, list[dict]]:
    """Conteúdo completo de data/itens_ficticios.json (itens, usuários e divergências)."""
    return seed.carregar_base()


@pytest.fixture(scope="session")
def itens_ficticios(base_ficticia) -> list[dict]:
    return base_ficticia["itens"]


@contextmanager
def _client_com_banco(db_path: Path, base: dict[str, list[dict]]):
    """Cria um banco SQLite em ``db_path``, popula com o seed e aponta a API para ele."""
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    database.Base.metadata.create_all(bind=engine)
    with TestingSession() as db:
        seed.popular_banco(
            db,
            base["itens"],
            base["usuarios"],
            base["divergencias"],
            ops_catalogo=base["ops"],
            estacoes_catalogo=base["estacoes"],
            favoritos=base["favoritos"],
            historico_buscas=base["historico_buscas"],
        )

    def _get_db_teste():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    anterior = app.dependency_overrides.get(database.get_db)
    app.dependency_overrides[database.get_db] = _get_db_teste
    try:
        # Sem "with": não dispara o lifespan (init_db) no banco real backend/gfer.db.
        yield TestClient(app)
    finally:
        if anterior is None:
            app.dependency_overrides.pop(database.get_db, None)
        else:
            app.dependency_overrides[database.get_db] = anterior
        engine.dispose()


@pytest.fixture(scope="session")
def client(tmp_path_factory, base_ficticia):
    """Banco compartilhado entre os testes que só LEEM dados (busca e ficha)."""
    db_path = tmp_path_factory.mktemp("db") / "gfer_teste.db"
    with _client_com_banco(db_path, base_ficticia) as c:
        yield c


@pytest.fixture
def client_isolado(tmp_path, base_ficticia):
    """Banco novo a cada teste, para testes que ALTERAM dados (PATCH de locação, POST de cadastro)."""
    with _client_com_banco(tmp_path / "gfer_isolado.db", base_ficticia) as c:
        yield c
