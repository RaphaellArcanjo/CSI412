"""Contrato e esqueleto inicial do Incremento 2 (UC02 e Registro de Divergências).

Define os schemas Pydantic acordados e as assinaturas/stubs mínimos de
``formatar_endereco``, ``atualizar_coordenada`` e consulta de divergências,
sem alterar o contrato JSON do Incremento 1 (UC01).
"""

from datetime import datetime

from pydantic import BaseModel
from sqlalchemy.orm import Session

try:
    from .models import FerramentaInsumo
    from .search import (
        ItemResponse,
        LocacaoResponse,
        _base_item_dict,
        get_item_by_id,
    )
except ImportError:
    from models import FerramentaInsumo
    from search import (
        ItemResponse,
        LocacaoResponse,
        _base_item_dict,
        get_item_by_id,
    )


class UsuarioResponse(BaseModel):
    id: int
    nome: str
    matricula: str | None = None
    perfil: str | None = None


class LocacaoFormatadaResponse(LocacaoResponse):
    endereco_formatado: str


class ItemLocacaoResponse(ItemResponse):
    locacao: LocacaoFormatadaResponse | None = None
    ultima_atualizacao: datetime | None = None


class LocacaoUpdateRequest(BaseModel):
    armario: str
    gaveta: str
    posicao: str
    registrar_divergencia: bool = False
    usuario_id: int | None = None


class LocacaoUpdateResponse(BaseModel):
    item: ItemLocacaoResponse
    divergencia_registrada: bool = False


class RegistroDivergenciaResponse(BaseModel):
    id: int
    ferramenta_id: int
    usuario_id: int | None = None
    valor_anterior: str | None = None
    valor_novo: str
    data_resolucao: datetime


# Aliases semânticos em português para facilitar importação entre módulos
AtualizacaoLocacaoRequest = LocacaoUpdateRequest
AtualizacaoLocacaoResponse = LocacaoUpdateResponse


def formatar_endereco(armario: str, gaveta: str, posicao: str) -> str:
    """Formata o endereço físico no padrão ``Armário-Gaveta-Posição``.

    TODO (Incremento 2 - UC02): implementar higienização e validação completa
    das coordenadas (normalização de caixa, espaços e formato esperado).
    """
    return f"{armario.strip()}-{gaveta.strip()}-{posicao.strip()}"


def serialize_item_locacao(item: FerramentaInsumo) -> ItemLocacaoResponse:
    """Serializa o item no contrato do Incremento 2 com ``endereco_formatado`` e ``ultima_atualizacao``."""
    data = _base_item_dict(item)
    if item.locacao is not None:
        data["locacao"] = LocacaoFormatadaResponse(
            armario=item.locacao.armario,
            gaveta=item.locacao.gaveta,
            posicao=item.locacao.posicao,
            endereco_formatado=formatar_endereco(
                item.locacao.armario,
                item.locacao.gaveta,
                item.locacao.posicao,
            ),
        )
    else:
        data["locacao"] = None
    data["ultima_atualizacao"] = item.ultima_atualizacao
    return ItemLocacaoResponse(**data)


def atualizar_coordenada(
    db: Session,
    item_id: int,
    dados: LocacaoUpdateRequest,
) -> LocacaoUpdateResponse | None:
    """Esqueleto de atualização de locação física (UC02) e extensão de divergência.

    TODO (Incremento 2 - UC02):
    - Validar campos obrigatórios e formato de ``armario``, ``gaveta`` e ``posicao``.
    - Obter ou criar registro em ``Locacao`` e vincular ao ``FerramentaInsumo``.
    - Atualizar ``ultima_atualizacao`` da ferramenta.
    - Quando houver divergência física, criar ``RegistroDivergencia`` com
      ``valor_anterior``, ``valor_novo``, ``data_resolucao``, ``ferramenta_id`` e ``usuario_id``.
    - Fazer ``db.commit()`` e ``db.refresh(item)``.
    """
    _ = dados  # Stub mínimo: ainda não aplica nem persiste as novas coordenadas.
    item = get_item_by_id(db=db, item_id=item_id)
    if item is None:
        return None

    return LocacaoUpdateResponse(
        item=serialize_item_locacao(item),
        divergencia_registrada=False,
    )


def listar_divergencias_item(
    db: Session,
    item_id: int,
) -> list[RegistroDivergenciaResponse] | None:
    """Esqueleto de consulta do histórico de divergências de um item.

    TODO (Incremento 2): buscar em ``RegistroDivergencia`` os registros de
    ``ferramenta_id == item_id`` ordenados por ``data_resolucao`` decrescente.
    """
    item = get_item_by_id(db=db, item_id=item_id)
    if item is None:
        return None

    return []
