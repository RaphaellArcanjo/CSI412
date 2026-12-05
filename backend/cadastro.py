"""Schemas Pydantic e serialização para o cadastro de ferramentas/insumos (POST /api/itens).

Parte 1: define os contratos de entrada e saída (``ItemCadastroRequest``,
``LocacaoCadastroInput``, ``FichaTecnicaCadastroInput``, ``DivergenciaCadastroInput``,
``DivergenciaCadastroResponse`` e ``ItemCadastroResponse``) e os serializadores
compatíveis com o UC01 e o UC02 existentes.
"""

from pydantic import BaseModel

try:
    from .models import FerramentaInsumo, RegistroDivergencia
    from .search import (
        ItemDetalheResponse,
        _formatar_timestamp_utc,
        serialize_item_detalhe,
    )
except ImportError:
    from models import FerramentaInsumo, RegistroDivergencia
    from search import (
        ItemDetalheResponse,
        _formatar_timestamp_utc,
        serialize_item_detalhe,
    )


class LocacaoCadastroInput(BaseModel):
    armario: str
    gaveta: str
    posicao: str


class FichaTecnicaCadastroInput(BaseModel):
    especificacoes_medidas: str | None = None
    url_imagem_ilustrativa: str | None = None
    observacoes_preparacao: str | None = None


class DivergenciaCadastroInput(BaseModel):
    registrar: bool = False
    observacao: str | None = None


class ItemCadastroRequest(BaseModel):
    usuario_id: int
    codigo_kardex: str | None = None
    numero: str | None = None
    codigo_ve: str | None = None
    medida_oring: str | None = None
    descricao: str
    tipo_item: str | None = None
    quantidade_padrao: int = 1
    status_disponibilidade: str = "Disponível"
    op: str | None = None
    estacao: str | None = None
    locacao: LocacaoCadastroInput
    ficha_tecnica: FichaTecnicaCadastroInput | None = None
    divergencia: DivergenciaCadastroInput | None = None


class DivergenciaCadastroResponse(BaseModel):
    id: int
    ferramenta_id: int
    usuario_id: int | None = None
    usuario_nome: str | None = None
    valor_anterior: str | None = None
    valor_novo: str
    observacao: str | None = None
    data_resolucao: str


class ItemCadastroResponse(BaseModel):
    item: ItemDetalheResponse
    divergencia_registrada: DivergenciaCadastroResponse | None = None


def serialize_item_cadastrado(item: FerramentaInsumo) -> ItemDetalheResponse:
    """Serializa o item cadastrado com locação formatada, ficha técnica e ``ultima_atualizacao``."""
    return serialize_item_detalhe(item)


def serialize_divergencia_cadastro(
    registro: RegistroDivergencia,
    usuario_nome: str | None = None,
) -> DivergenciaCadastroResponse:
    """Serializa o registro de divergência criado no cadastro (incluindo ``observacao``)."""
    return DivergenciaCadastroResponse(
        id=registro.id,
        ferramenta_id=registro.ferramenta_id,
        usuario_id=registro.usuario_id,
        usuario_nome=usuario_nome,
        valor_anterior=registro.valor_anterior,
        valor_novo=registro.valor_novo,
        observacao=registro.observacao,
        data_resolucao=_formatar_timestamp_utc(registro.data_resolucao) or "",
    )
