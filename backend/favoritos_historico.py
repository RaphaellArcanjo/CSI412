"""Domínio, schemas Pydantic e serialização para Favoritos e Histórico de Buscas (UC05 + UC01).

- Contratos de entrada para favoritar / alternar favorito com validação estrita de
  ``usuario_id`` e ``item_id`` (inteiros positivos > 0, rejeitando booleanos).
- Contratos de saída para favoritos (com resumo do ``FerramentaInsumo`` no padrão
  ``ItemResponse`` de ``search.py``) e para histórico recente de buscas (com
  ``filtros`` deserializado de JSON e timestamps em UTC ISO-8601 ``Z``).
- Regras de domínio transacionais com commit/rollback seguro:
  ``listar_favoritos``, ``favoritar_item``, ``remover_favorito``,
  ``alternar_favorito``, ``registrar_busca`` e ``listar_historico_buscas``.
"""

import json
from typing import Any

from pydantic import BaseModel, Field, ValidationInfo, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

try:
    from .locacao import RecursoNaoEncontradoError
    from .models import Favorito, FerramentaInsumo, HistoricoBusca, Usuario, _agora_utc_naive
    from .search import ItemResponse, _formatar_timestamp_utc, get_item_by_id, serialize_item
except ImportError:
    from locacao import RecursoNaoEncontradoError
    from models import Favorito, FerramentaInsumo, HistoricoBusca, Usuario, _agora_utc_naive
    from search import ItemResponse, _formatar_timestamp_utc, get_item_by_id, serialize_item


LIMITE_PADRAO_HISTORICO = 10
LIMITE_MAXIMO_HISTORICO = 50


class ErroValidacaoFavoritoHistorico(ValueError):
    """Lançada quando os parâmetros de favorito ou histórico são inválidos (HTTP 400)."""

    status_code = 400


class FavoritoRequest(BaseModel):
    usuario_id: int = Field(..., gt=0)
    item_id: int = Field(..., gt=0)

    @field_validator("usuario_id", "item_id", mode="before")
    @classmethod
    def _rejeitar_booleano(cls, valor: Any, info: ValidationInfo) -> Any:
        if isinstance(valor, bool):
            raise ValueError(
                f"{info.field_name} deve ser um número inteiro positivo, não booleano."
            )
        return valor


class FavoritoResponse(BaseModel):
    id: int | None = None
    usuario_id: int
    item_id: int
    favoritado: bool = True
    criado_em: str | None = None
    item: ItemResponse | None = None


class HistoricoBuscaResponse(BaseModel):
    id: int
    usuario_id: int | None = None
    termo_busca: str
    filtros: dict[str, Any] = Field(default_factory=dict)
    total_resultados: int = 0
    consultado_em: str | None = None


# Aliases semânticos para facilitar importação nos módulos de serviço e rotas
FavoritoToggleRequest = FavoritoRequest
FavoritoToggleResponse = FavoritoResponse


def serializar_filtros_json(filtros: dict[str, Any] | None) -> str:
    """Serializa um dicionário de filtros de busca para texto JSON determinístico."""
    if not filtros:
        return "{}"
    if not isinstance(filtros, dict):
        raise ErroValidacaoFavoritoHistorico(
            "O campo 'filtros' deve ser um dicionário JSON válido."
        )
    return json.dumps(filtros, ensure_ascii=False, sort_keys=True)


def deserializar_filtros_json(filtros_raw: str | dict[str, Any] | None) -> dict[str, Any]:
    """Deserializa o campo ``filtros`` (texto JSON no SQLite) para ``dict``."""
    if filtros_raw is None:
        return {}
    if isinstance(filtros_raw, dict):
        return dict(filtros_raw)
    if not isinstance(filtros_raw, str):
        return {}

    texto = filtros_raw.strip()
    if not texto:
        return {}
    try:
        dados = json.loads(texto)
    except (ValueError, TypeError):
        return {}
    return dados if isinstance(dados, dict) else {}


def serialize_favorito(
    favorito: Favorito,
    *,
    item: FerramentaInsumo | None = None,
    favoritado: bool = True,
) -> FavoritoResponse:
    """Serializa um vínculo de favorito e os dados do item no padrão ``ItemResponse``."""
    item_alvo = item if item is not None else getattr(favorito, "item", None)
    return FavoritoResponse(
        id=favorito.id,
        usuario_id=favorito.usuario_id,
        item_id=favorito.item_id,
        favoritado=favoritado,
        criado_em=_formatar_timestamp_utc(favorito.criado_em),
        item=serialize_item(item_alvo) if item_alvo is not None else None,
    )


def serialize_historico_busca(registro: HistoricoBusca) -> HistoricoBuscaResponse:
    """Serializa um registro de histórico de busca com ``filtros`` deserializado e timestamp UTC Z."""
    return HistoricoBuscaResponse(
        id=registro.id,
        usuario_id=registro.usuario_id,
        termo_busca=registro.termo_busca or "",
        filtros=deserializar_filtros_json(registro.filtros),
        total_resultados=int(registro.total_resultados or 0),
        consultado_em=_formatar_timestamp_utc(registro.consultado_em),
    )


def _validar_id_inteiro_positivo(valor: Any, nome_campo: str) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int) or valor <= 0:
        raise ErroValidacaoFavoritoHistorico(
            f"{nome_campo} deve ser um número inteiro positivo (> 0)."
        )
    return valor


def _obter_usuario_ou_404(db: Session, usuario_id: int) -> Usuario:
    uid = _validar_id_inteiro_positivo(usuario_id, "usuario_id")
    usuario = db.get(Usuario, uid)
    if usuario is None:
        raise RecursoNaoEncontradoError(
            f"Usuário com id '{uid}' não encontrado."
        )
    return usuario


def _obter_item_ou_404(db: Session, item_id: int) -> FerramentaInsumo:
    iid = _validar_id_inteiro_positivo(item_id, "item_id")
    item = get_item_by_id(db, iid)
    if item is None:
        raise RecursoNaoEncontradoError(
            f"Item/ferramenta com id '{iid}' não encontrado."
        )
    return item


def _buscar_vinculo_favorito(
    db: Session,
    usuario_id: int,
    item_id: int,
) -> Favorito | None:
    stmt = select(Favorito).where(
        Favorito.usuario_id == usuario_id,
        Favorito.item_id == item_id,
    )
    return db.scalars(stmt).first()


def _resposta_desfavoritado(
    usuario_id: int,
    item: FerramentaInsumo,
) -> FavoritoResponse:
    return FavoritoResponse(
        id=None,
        usuario_id=usuario_id,
        item_id=item.id,
        favoritado=False,
        criado_em=None,
        item=serialize_item(item),
    )


def listar_favoritos(db: Session, usuario_id: int) -> list[FavoritoResponse]:
    """Lista os itens favoritados por um usuário, ordenados do mais recente ao mais antigo.

    Valida a existência do usuário (``RecursoNaoEncontradoError`` / HTTP 404).
    """
    usuario = _obter_usuario_ou_404(db, usuario_id)

    stmt = (
        select(Favorito)
        .options(
            joinedload(Favorito.item).joinedload(FerramentaInsumo.ordem_producao),
            joinedload(Favorito.item).joinedload(FerramentaInsumo.estacao),
            joinedload(Favorito.item).joinedload(FerramentaInsumo.locacao),
            joinedload(Favorito.item).joinedload(FerramentaInsumo.ficha_tecnica),
        )
        .where(Favorito.usuario_id == usuario.id)
        .order_by(Favorito.criado_em.desc(), Favorito.id.desc())
    )
    favoritos = list(db.scalars(stmt).unique().all())
    return [serialize_favorito(fav) for fav in favoritos]


def favoritar_item(
    db: Session,
    usuario_id: int,
    item_id: int,
) -> FavoritoResponse:
    """Adiciona um item aos favoritos do usuário de forma idempotente.

    - Valida existência do usuário (404) e do item (404).
    - Se o vínculo ``(usuario_id, item_id)`` já existir, retorna o registro existente
      com ``favoritado=True`` sem duplicar.
    """
    usuario = _obter_usuario_ou_404(db, usuario_id)
    item = _obter_item_ou_404(db, item_id)

    existente = _buscar_vinculo_favorito(db, usuario.id, item.id)
    if existente is not None:
        return serialize_favorito(existente, item=item, favoritado=True)

    novo = Favorito(
        usuario_id=usuario.id,
        item_id=item.id,
        criado_em=_agora_utc_naive(),
    )
    try:
        db.add(novo)
        db.commit()
        db.refresh(novo)
        return serialize_favorito(novo, item=item, favoritado=True)
    except IntegrityError:
        db.rollback()
        existente = _buscar_vinculo_favorito(db, usuario.id, item.id)
        if existente is not None:
            return serialize_favorito(existente, item=item, favoritado=True)
        raise
    except Exception:
        db.rollback()
        raise


def remover_favorito(
    db: Session,
    usuario_id: int,
    item_id: int,
) -> FavoritoResponse:
    """Remove um item dos favoritos do usuário de forma idempotente.

    - Valida existência do usuário (404) e do item (404).
    - Se o vínculo existir, remove-o de forma transacional e retorna ``favoritado=False``.
    - Se o item já não estiver favoritado pelo usuário, mantém idempotência retornando
      ``favoritado=False`` com o resumo do item (sem lançar 404).
    """
    usuario = _obter_usuario_ou_404(db, usuario_id)
    item = _obter_item_ou_404(db, item_id)

    existente = _buscar_vinculo_favorito(db, usuario.id, item.id)
    if existente is None:
        return _resposta_desfavoritado(usuario.id, item)

    try:
        db.delete(existente)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return _resposta_desfavoritado(usuario.id, item)


def alternar_favorito(
    db: Session,
    usuario_id: int,
    item_id: int,
) -> FavoritoResponse:
    """Alterna o estado de favorito de um item para o usuário (toggle).

    - Valida existência do usuário (404) e do item (404).
    - Se já estiver favoritado, remove e retorna ``favoritado=False``.
    - Se não estiver favoritado, cria e retorna ``favoritado=True``.
    """
    usuario = _obter_usuario_ou_404(db, usuario_id)
    item = _obter_item_ou_404(db, item_id)

    existente = _buscar_vinculo_favorito(db, usuario.id, item.id)
    if existente is not None:
        try:
            db.delete(existente)
            db.commit()
        except Exception:
            db.rollback()
            raise
        return _resposta_desfavoritado(usuario.id, item)

    novo = Favorito(
        usuario_id=usuario.id,
        item_id=item.id,
        criado_em=_agora_utc_naive(),
    )
    try:
        db.add(novo)
        db.commit()
        db.refresh(novo)
        return serialize_favorito(novo, item=item, favoritado=True)
    except IntegrityError:
        db.rollback()
        existente = _buscar_vinculo_favorito(db, usuario.id, item.id)
        if existente is not None:
            return serialize_favorito(existente, item=item, favoritado=True)
        raise
    except Exception:
        db.rollback()
        raise


def registrar_busca(
    db: Session,
    usuario_id: int | None,
    termo_busca: str | None,
    filtros: dict[str, Any] | None = None,
    total_resultados: int = 0,
) -> HistoricoBuscaResponse | None:
    """Registra uma execução de busca em ``historico_buscas`` (``<<include>>`` do UC01).

    - Se ``usuario_id`` for informado mas inválido ou inexistente, converte para ``None``
      (busca anônima) para nunca quebrar o fluxo principal de busca do UC01.
    - Serializa ``filtros`` em texto JSON determinístico e grava ``consultado_em`` em UTC.
    - Em caso de falha de persistência, faz rollback seguro sem interromper o UC01.
    """
    usuario_id_valido: int | None = None
    if (
        usuario_id is not None
        and not isinstance(usuario_id, bool)
        and isinstance(usuario_id, int)
        and usuario_id > 0
    ):
        try:
            if db.get(Usuario, usuario_id) is not None:
                usuario_id_valido = usuario_id
        except SQLAlchemyError:
            db.rollback()
            usuario_id_valido = None

    termo_limpo = " ".join(str(termo_busca).strip().split())[:255] if termo_busca else ""
    try:
        filtros_json = serializar_filtros_json(filtros)
    except ErroValidacaoFavoritoHistorico:
        filtros_json = "{}"

    try:
        total_seguro = max(0, int(total_resultados))
    except (TypeError, ValueError):
        total_seguro = 0

    registro = HistoricoBusca(
        usuario_id=usuario_id_valido,
        termo_busca=termo_limpo,
        filtros=filtros_json,
        total_resultados=total_seguro,
        consultado_em=_agora_utc_naive(),
    )
    try:
        db.add(registro)
        db.commit()
        db.refresh(registro)
        return serialize_historico_busca(registro)
    except SQLAlchemyError:
        db.rollback()
        return None


def listar_historico_buscas(
    db: Session,
    usuario_id: int,
    limite: int = LIMITE_PADRAO_HISTORICO,
) -> list[HistoricoBuscaResponse]:
    """Lista o histórico recente de buscas de um usuário ordenado do mais recente ao mais antigo.

    - Valida existência do usuário (404).
    - Valida ``limite`` entre 1 e ``LIMITE_MAXIMO_HISTORICO`` (50), padrão 10.
    """
    usuario = _obter_usuario_ou_404(db, usuario_id)

    if (
        isinstance(limite, bool)
        or not isinstance(limite, int)
        or limite < 1
        or limite > LIMITE_MAXIMO_HISTORICO
    ):
        raise ErroValidacaoFavoritoHistorico(
            f"O parâmetro 'limite' deve ser um inteiro entre 1 e {LIMITE_MAXIMO_HISTORICO}."
        )

    stmt = (
        select(HistoricoBusca)
        .where(HistoricoBusca.usuario_id == usuario.id)
        .order_by(HistoricoBusca.consultado_em.desc(), HistoricoBusca.id.desc())
        .limit(limite)
    )
    registros = list(db.scalars(stmt).all())
    return [serialize_historico_busca(reg) for reg in registros]
