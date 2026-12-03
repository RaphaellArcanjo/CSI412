import sys
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "gfer.db"
SQLALCHEMY_DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
)


@event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    """Fornece uma sessão de banco de dados garantindo o fechamento ao final."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _garantir_colunas_incremento2(bind_engine: Engine) -> None:
    """Adiciona colunas novas em bancos SQLite já existentes sem apagar dados."""
    inspector = inspect(bind_engine)
    if not inspector.has_table("ferramentas_insumos"):
        return

    colunas = {col["name"] for col in inspector.get_columns("ferramentas_insumos")}
    if "ultima_atualizacao" not in colunas:
        with bind_engine.begin() as conn:
            conn.execute(
                text(
                    "ALTER TABLE ferramentas_insumos "
                    "ADD COLUMN ultima_atualizacao DATETIME"
                )
            )


def init_db(bind_engine: Engine = engine) -> None:
    """Importa os modelos, cria tabelas faltantes e garante compatibilidade do esquema."""
    if __name__ == "__main__":
        sys.modules.setdefault("database", sys.modules[__name__])

    try:
        from . import models  # noqa: F401
    except ImportError:
        import models  # noqa: F401

    Base.metadata.create_all(bind=bind_engine)
    _garantir_colunas_incremento2(bind_engine)


if __name__ == "__main__":
    init_db()
