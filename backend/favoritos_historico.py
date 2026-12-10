"""Schemas Pydantic e serialização para Favoritos e Histórico de Buscas (UC05 + UC01).

- Contratos de entrada para favoritar / alternar favorito com validação estrita de
  ``usuario_id`` e ``item_id`` (inteiros positivos > 0, rejeitando booleanos).
- Contratos de saída para favoritos (com resumo do ``FerramentaInsumo`` no padrão
  ``ItemResponse`` de ``search.py``) e para histórico recente de buscas (com
  ``filtros`` deserializado de JSON e timestamps em UTC ISO-8601 ``Z``).
"""

import json
from typing import Any

from pydantic import BaseModel, Field, ValidationInfo, field_validator

try:
    from .models import Favorito, FerramentaInsumo, HistoricoBusca
    from .search import ItemResponse, _formatar_timestamp_utc, serialize_item
except ImportError:
    from models import Favorito, FerramentaInsumo, HistoricoBusca
    from search import ItemResponse, _formatar_timestamp_utc, serialize_item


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
