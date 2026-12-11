from datetime import datetime, timezone
import re
from typing import Any
import unicodedata

from pydantic import BaseModel
from sqlalchemy import Engine, event, func, or_, select
from sqlalchemy.orm import Session, contains_eager, joinedload

try:
    from .models import Estacao, FerramentaInsumo, Locacao, OrdemProducao
except ImportError:
    from models import Estacao, FerramentaInsumo, Locacao, OrdemProducao


class LocacaoResponse(BaseModel):
    armario: str
    gaveta: str
    posicao: str
    endereco_formatado: str


class FichaTecnicaResponse(BaseModel):
    especificacoes_medidas: str | None = None
    url_imagem_ilustrativa: str | None = None
    observacoes_preparacao: str | None = None


class ItemResponse(BaseModel):
    id: int
    codigo_kardex: str | None = None
    numero: str | None = None
    codigo_ve: str | None = None
    medida_oring: str | None = None
    descricao: str
    tipo_item: str | None = None
    op: str | None = None
    estacao: str | None = None
    locacao: LocacaoResponse | None = None
    quantidade_padrao: int | None = None
    status_disponibilidade: str
    motivo_segregacao: str | None = None
    imagem_url: str | None = None
    ficha_tecnica: FichaTecnicaResponse | None = None
    ultima_atualizacao: str | None = None


class ItemDetalheResponse(ItemResponse):
    observacoes_tecnicas: str | None = None


def normalize_text(text: str | None) -> str:
    """Remove acentos, traços, pontos, espaços e pontuações simples e converte para minúsculas."""
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFKD", str(text))
    without_accents = "".join(
        ch for ch in decomposed if not unicodedata.combining(ch)
    )
    return re.sub(r"[^a-z0-9]", "", without_accents.lower())


@event.listens_for(Engine, "connect")
def _register_sqlite_norm_function(dbapi_connection, _connection_record) -> None:
    if hasattr(dbapi_connection, "create_function"):
        dbapi_connection.create_function("gfer_norm", 1, normalize_text)


def _ensure_norm_function(db: Session) -> None:
    pool_proxy = db.connection().connection
    raw_conn = getattr(pool_proxy, "driver_connection", pool_proxy)
    if hasattr(raw_conn, "create_function"):
        raw_conn.create_function("gfer_norm", 1, normalize_text)


def _registrar_historico_busca(
    db: Session,
    *,
    usuario_id: int | None,
    termo_busca: str,
    filtros: dict[str, Any],
    total_resultados: int,
) -> None:
    """Aciona o <<include>> Registrar Histórico de Buscas sem interromper o UC01."""
    try:
        from .favoritos_historico import registrar_busca
    except ImportError:
        from favoritos_historico import registrar_busca

    try:
        registrar_busca(
            db=db,
            usuario_id=usuario_id,
            termo_busca=termo_busca,
            filtros=filtros,
            total_resultados=total_resultados,
        )
    except Exception:
        # Garante que falhas no registro de histórico nunca quebrem a busca (UC01).
        db.rollback()


def search_items(
    db: Session,
    q: str | None = None,
    limit: int = 100,
    offset: int = 0,
    usuario_id: int | None = None,
    filtros: dict[str, Any] | None = None,
    registrar_historico: bool = True,
) -> list[FerramentaInsumo]:
    """Busca itens nos 8 campos combinados (UC01) aplicando normalização e registrando histórico."""
    termo_registrado = " ".join(q.strip().split()) if (q is not None and q.strip()) else ""
    filtros_aplicados: dict[str, Any] = dict(filtros) if isinstance(filtros, dict) else {}
    filtros_aplicados.setdefault("limit", limit)
    filtros_aplicados.setdefault("offset", offset)

    if q is None or not q.strip():
        stmt = (
            select(FerramentaInsumo)
            .options(
                joinedload(FerramentaInsumo.ordem_producao),
                joinedload(FerramentaInsumo.estacao),
                joinedload(FerramentaInsumo.locacao),
                joinedload(FerramentaInsumo.ficha_tecnica),
            )
            .order_by(FerramentaInsumo.id)
            .offset(offset)
            .limit(limit)
        )
        itens = list(db.scalars(stmt).unique().all())
    else:
        norm_q = normalize_text(q)
        if not norm_q:
            itens = []
        else:
            _ensure_norm_function(db)

            locacao_combinada = (
                func.coalesce(Locacao.armario, "")
                + func.coalesce(Locacao.gaveta, "")
                + func.coalesce(Locacao.posicao, "")
            )

            stmt = (
                select(FerramentaInsumo)
                .outerjoin(FerramentaInsumo.ordem_producao)
                .outerjoin(FerramentaInsumo.estacao)
                .outerjoin(FerramentaInsumo.locacao)
                .options(
                    contains_eager(FerramentaInsumo.ordem_producao),
                    contains_eager(FerramentaInsumo.estacao),
                    contains_eager(FerramentaInsumo.locacao),
                    joinedload(FerramentaInsumo.ficha_tecnica),
                )
                .where(
                    or_(
                        func.gfer_norm(OrdemProducao.codigo_op).contains(norm_q, autoescape=True),
                        func.gfer_norm(Estacao.nome).contains(norm_q, autoescape=True),
                        func.gfer_norm(Locacao.armario).contains(norm_q, autoescape=True),
                        func.gfer_norm(Locacao.gaveta).contains(norm_q, autoescape=True),
                        func.gfer_norm(Locacao.posicao).contains(norm_q, autoescape=True),
                        func.gfer_norm(locacao_combinada).contains(norm_q, autoescape=True),
                        func.gfer_norm(FerramentaInsumo.codigo_kardex).contains(norm_q, autoescape=True),
                        func.gfer_norm(FerramentaInsumo.numero).contains(norm_q, autoescape=True),
                        func.gfer_norm(FerramentaInsumo.codigo_ve).contains(norm_q, autoescape=True),
                        func.gfer_norm(FerramentaInsumo.medida_oring).contains(norm_q, autoescape=True),
                        func.gfer_norm(FerramentaInsumo.descricao).contains(norm_q, autoescape=True),
                    )
                )
                .order_by(FerramentaInsumo.id)
                .offset(offset)
                .limit(limit)
            )
            itens = list(db.scalars(stmt).unique().all())

    if registrar_historico:
        _registrar_historico_busca(
            db=db,
            usuario_id=usuario_id,
            termo_busca=termo_registrado,
            filtros=filtros_aplicados,
            total_resultados=len(itens),
        )

    return itens


def get_item_by_id(db: Session, item_id: int) -> FerramentaInsumo | None:
    """Retorna um item pelo ID carregando seus relacionamentos opcionais."""
    stmt = (
        select(FerramentaInsumo)
        .options(
            joinedload(FerramentaInsumo.ordem_producao),
            joinedload(FerramentaInsumo.estacao),
            joinedload(FerramentaInsumo.locacao),
            joinedload(FerramentaInsumo.ficha_tecnica),
        )
        .where(FerramentaInsumo.id == item_id)
    )
    return db.scalars(stmt).unique().first()


def _formatar_timestamp_utc(valor: datetime | str | None) -> str | None:
    """Formata um datetime (UTC) ou string ISO para UTC ISO-8601 com sufixo Z."""
    if valor is None:
        return None
    if isinstance(valor, str):
        texto = valor.strip()
        if not texto:
            return None
        if texto.endswith("Z"):
            return texto
        try:
            dt = datetime.fromisoformat(texto.replace("Z", "+00:00"))
        except ValueError:
            return texto
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc)
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    if valor.tzinfo is not None:
        valor = valor.astimezone(timezone.utc)
    return valor.strftime("%Y-%m-%dT%H:%M:%SZ")


def _base_item_dict(item: FerramentaInsumo) -> dict:
    if item.locacao is not None:
        armario_limpo = item.locacao.armario.strip()
        gaveta_limpa = item.locacao.gaveta.strip()
        posicao_limpa = item.locacao.posicao.strip()
        locacao_obj = LocacaoResponse(
            armario=item.locacao.armario,
            gaveta=item.locacao.gaveta,
            posicao=item.locacao.posicao,
            endereco_formatado=f"{armario_limpo}-{gaveta_limpa}-{posicao_limpa}",
        )
    else:
        locacao_obj = None

    ficha = item.ficha_tecnica
    imagem_url = (
        (ficha.imagem_url or ficha.url_imagem_ilustrativa)
        if ficha is not None
        else None
    )
    ficha_obj = (
        FichaTecnicaResponse(
            especificacoes_medidas=ficha.especificacoes_medidas,
            url_imagem_ilustrativa=ficha.url_imagem_ilustrativa or ficha.imagem_url,
            observacoes_preparacao=ficha.observacoes_preparacao or ficha.observacoes_tecnicas,
        )
        if ficha is not None
        else None
    )

    return {
        "id": item.id,
        "codigo_kardex": item.codigo_kardex,
        "numero": item.numero,
        "codigo_ve": item.codigo_ve,
        "medida_oring": item.medida_oring,
        "descricao": item.descricao,
        "tipo_item": item.tipo_item,
        "op": item.ordem_producao.codigo_op if item.ordem_producao is not None else None,
        "estacao": item.estacao.nome if item.estacao is not None else None,
        "locacao": locacao_obj,
        "quantidade_padrao": ficha.quantidade_padrao if ficha is not None else None,
        "status_disponibilidade": item.status_disponibilidade or "Disponível",
        "motivo_segregacao": item.motivo_segregacao,
        "imagem_url": imagem_url,
        "ficha_tecnica": ficha_obj,
        "ultima_atualizacao": _formatar_timestamp_utc(item.ultima_atualizacao),
    }


def serialize_item(item: FerramentaInsumo) -> ItemResponse:
    """Serializa um item para o contrato JSON padrão tratando relacionamentos nulos."""
    return ItemResponse(**_base_item_dict(item))


def serialize_item_detalhe(item: FerramentaInsumo) -> ItemDetalheResponse:
    """Serializa os detalhes completos e ficha técnica do item tratando relacionamentos nulos."""
    data = _base_item_dict(item)
    data["observacoes_tecnicas"] = (
        (
            item.ficha_tecnica.observacoes_tecnicas
            or item.ficha_tecnica.observacoes_preparacao
        )
        if item.ficha_tecnica is not None
        else None
    )
    return ItemDetalheResponse(**data)
