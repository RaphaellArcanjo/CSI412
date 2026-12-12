import os
import sys
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

BASE_DIR = Path(__file__).resolve().parent
_ENV_DB_PATH = os.getenv("GFER_DB_PATH")
DB_PATH = Path(_ENV_DB_PATH).resolve() if _ENV_DB_PATH else BASE_DIR / "gfer.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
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


_COLUNAS_COMPATIBILIDADE: dict[str, tuple[tuple[str, str], ...]] = {
    "ferramentas_insumos": (
        ("ultima_atualizacao", "DATETIME"),
        ("tipo_item", "VARCHAR(50)"),
        ("motivo_segregacao", "TEXT"),
    ),
    "fichas_tecnicas": (
        ("especificacoes_medidas", "TEXT"),
        ("url_imagem_ilustrativa", "VARCHAR(500)"),
        ("observacoes_preparacao", "TEXT"),
    ),
    "registros_divergencias": (
        ("observacao", "TEXT"),
    ),
    "favoritos": (
        ("criado_em", "DATETIME"),
    ),
    "historico_buscas": (
        ("usuario_id", "INTEGER"),
        ("termo_busca", "VARCHAR(255)"),
        ("filtros", "TEXT"),
        ("total_resultados", "INTEGER"),
        ("consultado_em", "DATETIME"),
    ),
}


def _garantir_colunas_compativeis(bind_engine: Engine) -> None:
    """Adiciona colunas novas em bancos SQLite já existentes sem apagar dados."""
    inspector = inspect(bind_engine)
    for tabela, colunas_novas in _COLUNAS_COMPATIBILIDADE.items():
        if not inspector.has_table(tabela):
            continue

        existentes = {col["name"] for col in inspector.get_columns(tabela)}
        faltantes = [
            (nome, tipo_sql)
            for nome, tipo_sql in colunas_novas
            if nome not in existentes
        ]
        if not faltantes:
            continue

        with bind_engine.begin() as conn:
            for nome, tipo_sql in faltantes:
                conn.execute(
                    text(f"ALTER TABLE {tabela} ADD COLUMN {nome} {tipo_sql}")
                )


def _garantir_indices_compativeis(bind_engine: Engine) -> None:
    """Garante restrições/índices de unicidade em tabelas já existentes de forma idempotente."""
    inspector = inspect(bind_engine)
    if not inspector.has_table("favoritos"):
        return

    colunas_alvo = ("usuario_id", "item_id")
    possui_unique = any(
        tuple(uc.get("column_names") or ()) == colunas_alvo
        for uc in inspector.get_unique_constraints("favoritos")
    ) or any(
        bool(idx.get("unique")) and tuple(idx.get("column_names") or ()) == colunas_alvo
        for idx in inspector.get_indexes("favoritos")
    )
    if possui_unique:
        return

    with bind_engine.begin() as conn:
        conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_favoritos_usuario_item "
                "ON favoritos (usuario_id, item_id)"
            )
        )


def _garantir_colunas_incremento2(bind_engine: Engine) -> None:
    """Alias mantido por compatibilidade com chamadas anteriores."""
    _garantir_colunas_compativeis(bind_engine)


def init_db(bind_engine: Engine = engine) -> None:
    """Importa os modelos, cria tabelas faltantes e garante compatibilidade do esquema."""
    if __name__ == "__main__":
        sys.modules.setdefault("database", sys.modules[__name__])

    try:
        from . import models  # noqa: F401
    except ImportError:
        import models  # noqa: F401

    Base.metadata.create_all(bind=bind_engine)
    _garantir_colunas_compativeis(bind_engine)
    _garantir_indices_compativeis(bind_engine)


if __name__ == "__main__":
    init_db()
