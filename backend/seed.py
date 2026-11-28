"""Carga de dados (seed) 100% fictícios do Consultor de Ferramentas GFER.

Lê ``data/itens_ficticios.json`` (mesmo contrato JSON combinado pelo grupo) e
popula o banco SQLite definido em ``database.py`` (``backend/gfer.db``) usando
os modelos de ``models.py``.

Uso (a partir da raiz do repositório)::

    python backend/seed.py            # recria as tabelas e insere os itens
    python backend/seed.py --manter   # só insere se o banco estiver vazio

RNF03: nenhum código Kardex, OP, estação, locação ou imagem é real.
"""

import argparse
import json
import sys
from pathlib import Path

try:
    from .database import Base, SessionLocal, engine
    from .models import Estacao, FerramentaInsumo, FichaTecnica, Locacao, OrdemProducao
except ImportError:
    from database import Base, SessionLocal, engine
    from models import Estacao, FerramentaInsumo, FichaTecnica, Locacao, OrdemProducao

from sqlalchemy import func, select
from sqlalchemy.orm import Session

ROOT_DIR = Path(__file__).resolve().parent.parent
DADOS_PADRAO = ROOT_DIR / "data" / "itens_ficticios.json"

MIN_ITENS = 15
MAX_ITENS = 20
QUANTIDADES_VALIDAS = {1, 5, 10, 20}  # unidade (dispositivos) ou kits de 5, 10, 20
CAMPOS_OBRIGATORIOS = (
    "id",
    "codigo_kardex",
    "numero",
    "codigo_ve",
    "descricao",
    "estacao",
    "locacao",
    "quantidade_padrao",
    "status_disponibilidade",
)


def carregar_itens(caminho: Path = DADOS_PADRAO) -> list[dict]:
    """Lê o JSON de itens fictícios e valida as regras do Incremento 1."""
    with open(caminho, encoding="utf-8") as arquivo:
        conteudo = json.load(arquivo)

    itens = conteudo["itens"] if isinstance(conteudo, dict) else conteudo
    validar_itens(itens)
    return itens


def validar_itens(itens: list[dict]) -> None:
    """Garante 15 a 20 itens, campos obrigatórios, IDs/Kardex únicos e quantidades válidas."""
    if not MIN_ITENS <= len(itens) <= MAX_ITENS:
        raise ValueError(
            f"A base fictícia deve ter entre {MIN_ITENS} e {MAX_ITENS} itens (tem {len(itens)})."
        )

    ids, kardex = set(), set()
    for item in itens:
        faltando = [c for c in CAMPOS_OBRIGATORIOS if item.get(c) in (None, "")]
        if faltando:
            raise ValueError(f"Item {item.get('id')} sem os campos obrigatórios: {faltando}")

        loc = item["locacao"]
        if not all(loc.get(c) for c in ("armario", "gaveta", "posicao")):
            raise ValueError(f"Item {item['id']}: locação precisa de armário, gaveta e posição (RNF07).")

        if item["quantidade_padrao"] not in QUANTIDADES_VALIDAS:
            raise ValueError(
                f"Item {item['id']}: quantidade_padrao {item['quantidade_padrao']} "
                f"inválida (use {sorted(QUANTIDADES_VALIDAS)})."
            )

        if item["id"] in ids:
            raise ValueError(f"ID duplicado: {item['id']}")
        if item["codigo_kardex"] in kardex:
            raise ValueError(f"Código Kardex duplicado: {item['codigo_kardex']}")
        ids.add(item["id"])
        kardex.add(item["codigo_kardex"])


def popular_banco(db: Session, itens: list[dict]) -> int:
    """Insere os itens (com OP, estação, locação e ficha técnica) e retorna a quantidade inserida."""
    ops: dict[str, OrdemProducao] = {}
    estacoes: dict[str, Estacao] = {}
    locacoes: dict[tuple[str, str, str], Locacao] = {}

    for dados in itens:
        op = None
        if dados.get("op"):
            op = ops.get(dados["op"])
            if op is None:
                op = OrdemProducao(codigo_op=dados["op"], descricao="OP fictícia")
                ops[dados["op"]] = op

        estacao = estacoes.get(dados["estacao"])
        if estacao is None:
            setor = dados["estacao"].rsplit(" ", 1)[0]
            estacao = Estacao(nome=dados["estacao"], setor=setor)
            estacoes[dados["estacao"]] = estacao

        loc = dados["locacao"]
        chave_loc = (loc["armario"], loc["gaveta"], loc["posicao"])
        locacao = locacoes.get(chave_loc)
        if locacao is None:
            locacao = Locacao(armario=loc["armario"], gaveta=loc["gaveta"], posicao=loc["posicao"])
            locacoes[chave_loc] = locacao

        ferramenta = FerramentaInsumo(
            id=dados["id"],
            codigo_kardex=dados["codigo_kardex"],
            numero=dados["numero"],
            codigo_ve=dados["codigo_ve"],
            medida_oring=dados.get("medida_oring"),
            descricao=dados["descricao"],
            status_disponibilidade=dados["status_disponibilidade"],
            ordem_producao=op,
            estacao=estacao,
            locacao=locacao,
            ficha_tecnica=FichaTecnica(
                quantidade_padrao=dados["quantidade_padrao"],
                imagem_url=dados.get("imagem_url"),
                observacoes_tecnicas=dados.get("observacoes_tecnicas"),
            ),
        )
        db.add(ferramenta)

    db.commit()
    return len(itens)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Popula o banco SQLite com itens 100% fictícios.")
    parser.add_argument(
        "--arquivo",
        type=Path,
        default=DADOS_PADRAO,
        help=f"JSON com os itens fictícios (padrão: {DADOS_PADRAO.relative_to(ROOT_DIR)})",
    )
    parser.add_argument(
        "--manter",
        action="store_true",
        help="Não apaga o banco; só insere se ainda não houver itens.",
    )
    args = parser.parse_args(argv)

    itens = carregar_itens(args.arquivo)

    if not args.manter:
        Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        existentes = db.scalar(select(func.count()).select_from(FerramentaInsumo))
        if existentes:
            print(f"Banco já possui {existentes} itens; nada foi inserido (--manter).")
            return 0
        total = popular_banco(db, itens)

    print(f"{total} itens fictícios inseridos em {engine.url.database}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
