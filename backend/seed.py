"""Carga de dados (seed) 100% fictícios do Consultor de Ferramentas GFER.

Lê ``data/itens_ficticios.json`` (mesmo contrato JSON combinado pelo grupo) e
popula o banco SQLite definido em ``database.py`` (``backend/gfer.db``) usando
os modelos de ``models.py``:

- Incremento 1: itens, OPs, estações, locações e fichas técnicas.
- Incremento 2: usuários fictícios (Ferramenteiro e Usuário de Consulta),
  ``ultima_atualizacao`` dos itens e registros iniciais de divergência.
- Incremento 3: catálogo de OPs e estações (inclusive sem itens, para o
  formulário de cadastro), ``tipo_item``, ``especificacoes_medidas`` e status
  alinhados ao POST /api/itens (Disponível, Indisponível, Segregado).
- Incremento 4: ``motivo_segregacao`` preenchido nos itens indisponíveis ou
  segregados (quebra, desgaste, calibração ou falta de estoque).
- Incremento 5: favoritos e histórico recente de buscas fictícios por usuário.

Uso (a partir da raiz do repositório)::

    python backend/seed.py            # recria as tabelas e insere os dados
    python backend/seed.py --manter   # só insere se o banco estiver vazio

RNF03: nenhum código Kardex, OP, estação, locação, usuário ou imagem é real.
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    from . import models as _models
    from .database import Base, SessionLocal, engine, init_db
    from .models import (
        Estacao,
        FerramentaInsumo,
        FichaTecnica,
        Locacao,
        OrdemProducao,
        RegistroDivergencia,
        Usuario,
    )
except ImportError:
    import models as _models
    from database import Base, SessionLocal, engine, init_db
    from models import (
        Estacao,
        FerramentaInsumo,
        FichaTecnica,
        Locacao,
        OrdemProducao,
        RegistroDivergencia,
        Usuario,
    )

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

PERFIL_FERRAMENTEIRO = "Ferramenteiro"
PERFIL_CONSULTA = "Usuário de Consulta"
PERFIS_VALIDOS = {PERFIL_FERRAMENTEIRO, PERFIL_CONSULTA}

# Incremento 3: mesmos valores aceitos pelo POST /api/itens e pelo formulário de cadastro.
STATUS_VALIDOS = {"Disponível", "Indisponível", "Segregado"}
TIPOS_ITEM_VALIDOS = {"Ferramenta", "Insumo"}


# --------------------------------------------------------------------------- #
# Leitura e validação
# --------------------------------------------------------------------------- #

def parse_data_utc(valor: str | None) -> datetime | None:
    """Converte ISO-8601 (ex.: ``2026-11-18T13:20:00Z``) em ``datetime`` UTC sem fuso (padrão do banco)."""
    if not valor:
        return None
    dt = datetime.fromisoformat(valor.replace("Z", "+00:00"))
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def endereco(locacao: dict) -> str:
    """Formata a locação no padrão Armário-Gaveta-Posição (ex.: ``A1-G03-P05``)."""
    return f"{locacao['armario']}-{locacao['gaveta']}-{locacao['posicao']}"


def carregar_base(caminho: Path = DADOS_PADRAO) -> dict[str, list[dict]]:
    """Lê o JSON fictício completo (catálogo de OPs/estações, itens, usuários e divergências) e valida tudo."""
    with open(caminho, encoding="utf-8") as arquivo:
        conteudo = json.load(arquivo)

    if isinstance(conteudo, list):  # formato antigo: só a lista de itens
        conteudo = {"itens": conteudo}

    base = {
        "itens": conteudo["itens"],
        "usuarios": conteudo.get("usuarios", []),
        "divergencias": conteudo.get("divergencias", []),
        "ops": conteudo.get("ops", []),
        "estacoes": conteudo.get("estacoes", []),
        "favoritos": conteudo.get("favoritos", []),
        "historico_buscas": conteudo.get("historico_buscas", []),
    }
    validar_itens(base["itens"])
    validar_usuarios(base["usuarios"])
    validar_divergencias(base["divergencias"], base["itens"], base["usuarios"])
    validar_catalogo(base["ops"], base["estacoes"])
    validar_favoritos(base["favoritos"], base["itens"], base["usuarios"])
    validar_historico_buscas(base["historico_buscas"], base["usuarios"])
    return base


def carregar_itens(caminho: Path = DADOS_PADRAO) -> list[dict]:
    """Atalho mantido do Incremento 1: retorna só a lista de itens validada."""
    return carregar_base(caminho)["itens"]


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

        if item["status_disponibilidade"] not in STATUS_VALIDOS:
            raise ValueError(
                f"Item {item['id']}: status_disponibilidade '{item['status_disponibilidade']}' "
                f"inválido (use {sorted(STATUS_VALIDOS)})."
            )

        motivo = (item.get("motivo_segregacao") or "").strip()
        if item["status_disponibilidade"] == "Disponível" and motivo:
            raise ValueError(f"Item {item['id']}: item Disponível não deve ter motivo_segregacao.")
        if item["status_disponibilidade"] in {"Indisponível", "Segregado"} and not motivo:
            raise ValueError(
                f"Item {item['id']}: status '{item['status_disponibilidade']}' exige motivo_segregacao."
            )

        if item.get("tipo_item") is not None and item["tipo_item"] not in TIPOS_ITEM_VALIDOS:
            raise ValueError(
                f"Item {item['id']}: tipo_item '{item['tipo_item']}' inválido (use {sorted(TIPOS_ITEM_VALIDOS)})."
            )

        if item.get("ultima_atualizacao"):
            try:
                parse_data_utc(item["ultima_atualizacao"])
            except ValueError as erro:
                raise ValueError(
                    f"Item {item['id']}: ultima_atualizacao inválida ({item['ultima_atualizacao']})."
                ) from erro

        if item["id"] in ids:
            raise ValueError(f"ID duplicado: {item['id']}")
        if item["codigo_kardex"] in kardex:
            raise ValueError(f"Código Kardex duplicado: {item['codigo_kardex']}")
        ids.add(item["id"])
        kardex.add(item["codigo_kardex"])


def validar_catalogo(ops: list[dict], estacoes: list[dict]) -> None:
    """Catálogo de apoio ao cadastro (UC03): códigos de OP e nomes de estação únicos e preenchidos."""
    codigos = [op.get("codigo_op") for op in ops]
    if any(not c for c in codigos):
        raise ValueError("Toda OP do catálogo precisa de 'codigo_op'.")
    if len(set(codigos)) != len(codigos):
        raise ValueError("Há códigos de OP repetidos no catálogo.")

    nomes = [e.get("nome") for e in estacoes]
    if any(not n for n in nomes):
        raise ValueError("Toda estação do catálogo precisa de 'nome'.")
    if len(set(nomes)) != len(nomes):
        raise ValueError("Há estações repetidas no catálogo.")


def validar_usuarios(usuarios: list[dict]) -> None:
    """Exige IDs/matrículas únicos, perfis conhecidos e pelo menos um usuário de cada perfil."""
    if not usuarios:
        return

    ids, matriculas = set(), set()
    for usuario in usuarios:
        if not usuario.get("id") or not usuario.get("nome"):
            raise ValueError(f"Usuário sem id ou nome: {usuario}")
        if usuario.get("perfil") not in PERFIS_VALIDOS:
            raise ValueError(
                f"Usuário {usuario['id']}: perfil '{usuario.get('perfil')}' inválido "
                f"(use {sorted(PERFIS_VALIDOS)})."
            )
        if usuario["id"] in ids:
            raise ValueError(f"ID de usuário duplicado: {usuario['id']}")
        if usuario.get("matricula") and usuario["matricula"] in matriculas:
            raise ValueError(f"Matrícula duplicada: {usuario['matricula']}")
        ids.add(usuario["id"])
        matriculas.add(usuario.get("matricula"))

    perfis = {u["perfil"] for u in usuarios}
    if perfis != PERFIS_VALIDOS:
        raise ValueError(f"A base precisa de ao menos um usuário de cada perfil: {sorted(PERFIS_VALIDOS)}.")


def validar_divergencias(divergencias: list[dict], itens: list[dict], usuarios: list[dict]) -> None:
    """Confere se cada divergência aponta para item e Ferramenteiro existentes e é coerente com a locação atual.

    Regra de coerência: a divergência mais recente de cada item precisa ter
    ``valor_novo`` igual ao endereço atual do item, e ``data_resolucao`` não pode
    ser posterior à ``ultima_atualizacao`` do item.
    """
    if not divergencias:
        return

    itens_por_id = {i["id"]: i for i in itens}
    usuarios_por_id = {u["id"]: u for u in usuarios}
    ids: set[int] = set()
    mais_recente: dict[int, dict] = {}

    for div in divergencias:
        if div.get("id") in ids:
            raise ValueError(f"ID de divergência duplicado: {div.get('id')}")
        ids.add(div.get("id"))

        item = itens_por_id.get(div.get("ferramenta_id"))
        if item is None:
            raise ValueError(f"Divergência {div.get('id')}: ferramenta {div.get('ferramenta_id')} não existe.")

        usuario = usuarios_por_id.get(div.get("usuario_id"))
        if usuario is None or usuario["perfil"] != PERFIL_FERRAMENTEIRO:
            raise ValueError(
                f"Divergência {div['id']}: usuario_id {div.get('usuario_id')} precisa ser um Ferramenteiro."
            )

        if not div.get("valor_novo"):
            raise ValueError(f"Divergência {div['id']}: valor_novo é obrigatório.")

        data = parse_data_utc(div.get("data_resolucao"))
        if data is None:
            raise ValueError(f"Divergência {div['id']}: data_resolucao é obrigatória.")

        ultima = parse_data_utc(item.get("ultima_atualizacao"))
        if ultima is not None and data > ultima:
            raise ValueError(
                f"Divergência {div['id']}: data_resolucao posterior à ultima_atualizacao do item {item['id']}."
            )

        atual = mais_recente.get(item["id"])
        if atual is None or data >= parse_data_utc(atual["data_resolucao"]):
            mais_recente[item["id"]] = div

    for item_id, div in mais_recente.items():
        esperado = endereco(itens_por_id[item_id]["locacao"])
        if div["valor_novo"] != esperado:
            raise ValueError(
                f"Divergência {div['id']}: valor_novo '{div['valor_novo']}' difere da locação "
                f"atual do item {item_id} ('{esperado}')."
            )


def validar_favoritos(favoritos: list[dict], itens: list[dict], usuarios: list[dict]) -> None:
    """Confere se cada favorito aponta para usuário/item existentes e sem duplicidade."""
    if not favoritos:
        return

    itens_ids = {i["id"] for i in itens}
    usuarios_ids = {u["id"] for u in usuarios}
    pares: set[tuple[int, int]] = set()
    ids: set[int] = set()

    for fav in favoritos:
        if fav.get("id") in ids:
            raise ValueError(f"ID de favorito duplicado: {fav.get('id')}")
        ids.add(fav.get("id"))

        uid, iid = fav.get("usuario_id"), fav.get("item_id")
        if uid not in usuarios_ids:
            raise ValueError(f"Favorito {fav.get('id')}: usuario_id {uid} não existe.")
        if iid not in itens_ids:
            raise ValueError(f"Favorito {fav.get('id')}: item_id {iid} não existe.")
        if (uid, iid) in pares:
            raise ValueError(f"Favorito duplicado para usuário {uid} e item {iid}.")
        pares.add((uid, iid))
        if fav.get("criado_em"):
            parse_data_utc(fav["criado_em"])


def validar_historico_buscas(historico: list[dict], usuarios: list[dict]) -> None:
    """Confere termos, filtros JSON, contagem não negativa e usuários das buscas iniciais."""
    if not historico:
        return

    usuarios_ids = {u["id"] for u in usuarios}
    ids: set[int] = set()

    for reg in historico:
        if reg.get("id") in ids:
            raise ValueError(f"ID de histórico duplicado: {reg.get('id')}")
        ids.add(reg.get("id"))

        uid = reg.get("usuario_id")
        if uid is not None and uid not in usuarios_ids:
            raise ValueError(f"Histórico {reg.get('id')}: usuario_id {uid} não existe.")
        if not isinstance(reg.get("termo_busca"), str) or not reg["termo_busca"].strip():
            raise ValueError(f"Histórico {reg.get('id')}: termo_busca obrigatório.")
        filtros = reg.get("filtros")
        if filtros is not None and not isinstance(filtros, dict):
            raise ValueError(f"Histórico {reg.get('id')}: filtros deve ser um objeto JSON.")
        total = reg.get("total_resultados", 0)
        if isinstance(total, bool) or not isinstance(total, int) or total < 0:
            raise ValueError(f"Histórico {reg.get('id')}: total_resultados inválido ({total}).")
        if parse_data_utc(reg.get("consultado_em")) is None:
            raise ValueError(f"Histórico {reg.get('id')}: consultado_em é obrigatório.")


# --------------------------------------------------------------------------- #
# Gravação no banco
# --------------------------------------------------------------------------- #

def _somente_colunas_do_modelo(modelo, valores: dict) -> dict:
    """Mantém só os campos que existem no modelo.

    Permite rodar o mesmo seed antes e depois das colunas novas do Incremento 3
    (``tipo_item``, ``especificacoes_medidas``, ``url_imagem_ilustrativa``,
    ``observacoes_preparacao``) chegarem ao ``models.py``.
    """
    colunas = set(modelo.__table__.columns.keys())
    return {k: v for k, v in valores.items() if k in colunas}


def popular_banco(
    db: Session,
    itens: list[dict],
    usuarios: list[dict] | None = None,
    divergencias: list[dict] | None = None,
    ops_catalogo: list[dict] | None = None,
    estacoes_catalogo: list[dict] | None = None,
    favoritos: list[dict] | None = None,
    historico_buscas: list[dict] | None = None,
) -> int:
    """Insere catálogo de OPs/estações, usuários, itens, divergências, favoritos e histórico de buscas."""
    for dados in usuarios or []:
        db.add(
            Usuario(
                id=dados["id"],
                nome=dados["nome"],
                matricula=dados.get("matricula"),
                perfil=dados["perfil"],
            )
        )

    ops: dict[str, OrdemProducao] = {}
    estacoes: dict[str, Estacao] = {}
    locacoes: dict[tuple[str, str, str], Locacao] = {}

    # Catálogo de apoio ao cadastro (UC03): OPs e estações podem existir sem itens vinculados.
    for dados in ops_catalogo or []:
        ops[dados["codigo_op"]] = OrdemProducao(
            codigo_op=dados["codigo_op"], descricao=dados.get("descricao") or "OP fictícia"
        )
        db.add(ops[dados["codigo_op"]])
    for dados in estacoes_catalogo or []:
        estacoes[dados["nome"]] = Estacao(
            nome=dados["nome"], setor=dados.get("setor") or dados["nome"].rsplit(" ", 1)[0]
        )
        db.add(estacoes[dados["nome"]])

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

        ficha = FichaTecnica(
            **_somente_colunas_do_modelo(
                FichaTecnica,
                {
                    "quantidade_padrao": dados["quantidade_padrao"],
                    "imagem_url": dados.get("imagem_url"),
                    "observacoes_tecnicas": dados.get("observacoes_tecnicas"),
                    # Campos do Incremento 3 (ficha técnica do cadastro UC03)
                    "especificacoes_medidas": dados.get("especificacoes_medidas"),
                    "url_imagem_ilustrativa": dados.get("imagem_url"),
                    "observacoes_preparacao": dados.get("observacoes_tecnicas"),
                },
            )
        )

        ferramenta = FerramentaInsumo(
            ordem_producao=op,
            estacao=estacao,
            locacao=locacao,
            ficha_tecnica=ficha,
            **_somente_colunas_do_modelo(
                FerramentaInsumo,
                {
                    "id": dados["id"],
                    "codigo_kardex": dados["codigo_kardex"],
                    "numero": dados["numero"],
                    "codigo_ve": dados["codigo_ve"],
                    "medida_oring": dados.get("medida_oring"),
                    "descricao": dados["descricao"],
                    "tipo_item": dados.get("tipo_item"),
                    "status_disponibilidade": dados["status_disponibilidade"],
                    "motivo_segregacao": dados.get("motivo_segregacao"),
                    "ultima_atualizacao": parse_data_utc(dados.get("ultima_atualizacao")),
                },
            ),
        )
        db.add(ferramenta)

    db.flush()  # garante usuários e itens antes das divergências (FKs)

    # Em ordem cronológica: o id crescente acompanha a data de resolução.
    for dados in sorted(divergencias or [], key=lambda d: (parse_data_utc(d["data_resolucao"]), d["id"])):
        db.add(
            RegistroDivergencia(
                id=dados["id"],
                ferramenta_id=dados["ferramenta_id"],
                usuario_id=dados["usuario_id"],
                valor_anterior=dados.get("valor_anterior"),
                valor_novo=dados["valor_novo"],
                data_resolucao=parse_data_utc(dados["data_resolucao"]),
            )
        )

    # Incremento 5: só insere favoritos/histórico quando os modelos já existem em models.py.
    favorito_cls = getattr(_models, "Favorito", None)
    if favorito_cls is not None:
        for dados in sorted(favoritos or [], key=lambda f: (parse_data_utc(f["criado_em"]), f["id"])):
            db.add(
                favorito_cls(
                    id=dados["id"],
                    usuario_id=dados["usuario_id"],
                    item_id=dados["item_id"],
                    criado_em=parse_data_utc(dados.get("criado_em")),
                )
            )

    historico_cls = getattr(_models, "HistoricoBusca", None)
    if historico_cls is not None:
        for dados in sorted(historico_buscas or [], key=lambda h: (parse_data_utc(h["consultado_em"]), h["id"])):
            filtros_json = json.dumps(dados.get("filtros") or {}, ensure_ascii=False, sort_keys=True)
            db.add(
                historico_cls(
                    id=dados["id"],
                    usuario_id=dados.get("usuario_id"),
                    termo_busca=dados["termo_busca"],
                    filtros=filtros_json,
                    total_resultados=dados.get("total_resultados", 0),
                    consultado_em=parse_data_utc(dados["consultado_em"]),
                )
            )

    db.commit()
    return len(itens)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Popula o banco SQLite com dados 100% fictícios.")
    parser.add_argument(
        "--arquivo",
        type=Path,
        default=DADOS_PADRAO,
        help=f"JSON com os dados fictícios (padrão: {DADOS_PADRAO.relative_to(ROOT_DIR)})",
    )
    parser.add_argument(
        "--manter",
        action="store_true",
        help="Não apaga o banco; só insere se ainda não houver itens.",
    )
    args = parser.parse_args(argv)

    base = carregar_base(args.arquivo)

    if not args.manter:
        Base.metadata.drop_all(bind=engine)
    init_db(engine)

    with SessionLocal() as db:
        existentes = db.scalar(select(func.count()).select_from(FerramentaInsumo))
        if existentes:
            print(f"Banco já possui {existentes} itens; nada foi inserido (--manter).")
            return 0
        total = popular_banco(
            db,
            base["itens"],
            base["usuarios"],
            base["divergencias"],
            ops_catalogo=base["ops"],
            estacoes_catalogo=base["estacoes"],
            favoritos=base["favoritos"],
            historico_buscas=base["historico_buscas"],
        )

    print(
        f"{total} itens, {len(base['usuarios'])} usuários, {len(base['divergencias'])} divergências, "
        f"{len(base['ops'])} OPs, {len(base['estacoes'])} estações, {len(base['favoritos'])} favoritos e "
        f"{len(base['historico_buscas'])} buscas fictícias inseridos em {engine.url.database}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
