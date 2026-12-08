"""Schemas Pydantic e serialização para Gestão de Disponibilidade e Segregação (UC04).

Etapa 1: define os contratos de entrada e saída para alteração de disponibilidade e
segregação de ferramentas/insumos, além do serializador compatível com UTC ISO-8601 ``Z``.
"""

from pydantic import BaseModel

try:
    from .models import FerramentaInsumo
    from .search import _formatar_timestamp_utc
except ImportError:
    from models import FerramentaInsumo
    from search import _formatar_timestamp_utc


STATUS_DISPONIBILIDADE_VALIDOS: dict[str, str] = {
    "disponivel": "Disponível",
    "indisponivel": "Indisponível",
    "segregado": "Segregado",
}


class DisponibilidadeUpdateRequest(BaseModel):
    usuario_id: int
    status_disponibilidade: str
    motivo_segregacao: str | None = None


class DisponibilidadeUpdateResponse(BaseModel):
    id: int
    codigo_kardex: str | None = None
    status_disponibilidade: str
    motivo_segregacao: str | None = None
    ultima_atualizacao: str | None = None


# Aliases semânticos em português para facilitar importação entre módulos
AtualizacaoDisponibilidadeRequest = DisponibilidadeUpdateRequest
AtualizacaoDisponibilidadeResponse = DisponibilidadeUpdateResponse


def serialize_disponibilidade(item: FerramentaInsumo) -> DisponibilidadeUpdateResponse:
    """Serializa o status de disponibilidade, motivo de segregação e ``ultima_atualizacao``."""
    return DisponibilidadeUpdateResponse(
        id=item.id,
        codigo_kardex=item.codigo_kardex,
        status_disponibilidade=item.status_disponibilidade or "Disponível",
        motivo_segregacao=item.motivo_segregacao,
        ultima_atualizacao=_formatar_timestamp_utc(item.ultima_atualizacao),
    )
