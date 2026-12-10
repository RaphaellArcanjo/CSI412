"""Domínio, schemas Pydantic e serialização para Gestão de Disponibilidade e Segregação (UC04).

- Contratos de entrada e saída para alteração de disponibilidade e segregação.
- Regra de domínio ``alterar_disponibilidade`` (alias ``alterarDisponibilidade``) com
  verificação de usuário/perfil ``Ferramenteiro``, validação de status permitidos,
  obrigatoriedade/limpeza de ``motivo_segregacao`` e persistência atômica com rollback.
"""

from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session

try:
    from .database import SessionLocal
    from .locacao import (
        PERFIL_AUTORIZADO_LOCACAO,
        PermissaoNegadaError,
        RecursoNaoEncontradoError,
    )
    from .models import FerramentaInsumo, Usuario
    from .search import _formatar_timestamp_utc, normalize_text
except ImportError:
    from database import SessionLocal
    from locacao import (
        PERFIL_AUTORIZADO_LOCACAO,
        PermissaoNegadaError,
        RecursoNaoEncontradoError,
    )
    from models import FerramentaInsumo, Usuario
    from search import _formatar_timestamp_utc, normalize_text


STATUS_DISPONIBILIDADE_VALIDOS: dict[str, str] = {
    "disponivel": "Disponível",
    "indisponivel": "Indisponível",
    "segregado": "Segregado",
}

STATUS_QUE_EXIGEM_MOTIVO: frozenset[str] = frozenset({"Indisponível", "Segregado"})


class ErroValidacaoDisponibilidade(ValueError):
    """Lançada quando status_disponibilidade ou motivo_segregacao são inválidos (HTTP 400)."""

    status_code = 400


class DisponibilidadeUpdateRequest(BaseModel):
    usuario_id: int
    status_disponibilidade: str
    motivo_segregacao: str | None = None

    @field_validator("usuario_id", mode="before")
    @classmethod
    def _rejeitar_bool_usuario_id(cls, valor: Any) -> Any:
        if isinstance(valor, bool):
            raise ValueError("usuario_id deve ser um número inteiro, não booleano.")
        return valor


class DisponibilidadeUpdateResponse(BaseModel):
    id: int
    codigo_kardex: str | None = None
    status_disponibilidade: str
    motivo_segregacao: str | None = None
    ultima_atualizacao: str | None = None


# Aliases semânticos em português para facilitar importação entre módulos
AtualizacaoDisponibilidadeRequest = DisponibilidadeUpdateRequest
AtualizacaoDisponibilidadeResponse = DisponibilidadeUpdateResponse


@contextmanager
def _obter_sessao(db: Session | None) -> Iterator[Session]:
    """Reutiliza a sessão fornecida ou abre uma nova sessão via ``SessionLocal``."""
    if db is not None:
        yield db
        return

    nova_sessao = SessionLocal()
    try:
        yield nova_sessao
    finally:
        nova_sessao.close()


def _limpar_motivo(valor: str | None) -> str | None:
    if valor is None:
        return None
    if not isinstance(valor, str):
        raise ErroValidacaoDisponibilidade(
            "O campo 'motivo_segregacao' deve ser uma string."
        )
    texto = " ".join(valor.strip().split())
    return texto if texto else None


def _validar_status_disponibilidade(valor: str | None) -> str:
    if valor is None or not isinstance(valor, str) or not valor.strip():
        raise ErroValidacaoDisponibilidade(
            "O campo 'status_disponibilidade' é obrigatório. "
            "Valores aceitos: Disponível, Indisponível, Segregado."
        )
    chave = normalize_text(valor)
    canonico = STATUS_DISPONIBILIDADE_VALIDOS.get(chave)
    if canonico is None:
        raise ErroValidacaoDisponibilidade(
            f"status_disponibilidade inválido: '{valor}'. "
            "Valores aceitos: Disponível, Indisponível, Segregado."
        )
    return canonico


def _resolver_motivo_segregacao(
    status_canonico: str,
    motivo: str | None,
) -> str | None:
    if status_canonico == "Disponível":
        return None

    motivo_limpo = _limpar_motivo(motivo)
    if status_canonico in STATUS_QUE_EXIGEM_MOTIVO and not motivo_limpo:
        raise ErroValidacaoDisponibilidade(
            f"O campo 'motivo_segregacao' é obrigatório quando "
            f"status_disponibilidade for '{status_canonico}'."
        )
    return motivo_limpo


def serialize_disponibilidade(item: FerramentaInsumo) -> DisponibilidadeUpdateResponse:
    """Serializa o status de disponibilidade, motivo de segregação e ``ultima_atualizacao``."""
    return DisponibilidadeUpdateResponse(
        id=item.id,
        codigo_kardex=item.codigo_kardex,
        status_disponibilidade=item.status_disponibilidade or "Disponível",
        motivo_segregacao=item.motivo_segregacao,
        ultima_atualizacao=_formatar_timestamp_utc(item.ultima_atualizacao),
    )


def alterar_disponibilidade(
    item_id: int,
    dados: DisponibilidadeUpdateRequest | None = None,
    *,
    usuario_id: int | None = None,
    status_disponibilidade: str | None = None,
    motivo_segregacao: str | None = None,
    db: Session | None = None,
) -> DisponibilidadeUpdateResponse:
    """Altera o status de disponibilidade e o motivo de segregação de um item (UC04).

    Regras aplicadas:
    1. Valida existência do usuário (``usuario_id``) e exige perfil ``'Ferramenteiro'``.
    2. Valida existência do item (``item_id``).
    3. Normaliza e valida ``status_disponibilidade`` em ``{Disponível, Indisponível, Segregado}``.
    4. Exige ``motivo_segregacao`` não vazio para ``Segregado`` ou ``Indisponível``; limpa para
       ``None`` quando o item retorna para ``Disponível``.
    5. Atualiza ``status_disponibilidade``, ``motivo_segregacao`` e ``ultima_atualizacao``
       (UTC ISO-8601 ``Z``) de forma atômica com ``rollback`` em caso de falha.
    """
    if dados is not None:
        usuario_id = dados.usuario_id
        status_disponibilidade = dados.status_disponibilidade
        motivo_segregacao = dados.motivo_segregacao

    with _obter_sessao(db) as session:
        usuario = session.get(Usuario, usuario_id) if usuario_id is not None else None
        if usuario is None:
            raise RecursoNaoEncontradoError(
                f"Usuário com id '{usuario_id}' não encontrado."
            )

        perfil_normalizado = (usuario.perfil or "").strip().casefold()
        if perfil_normalizado != PERFIL_AUTORIZADO_LOCACAO:
            raise PermissaoNegadaError(
                "Permissão negada: apenas usuários com perfil 'Ferramenteiro' "
                "podem alterar a disponibilidade."
            )

        item = session.get(FerramentaInsumo, item_id)
        if item is None:
            raise RecursoNaoEncontradoError(
                f"Item/ferramenta com id '{item_id}' não encontrado."
            )

        status_canonico = _validar_status_disponibilidade(status_disponibilidade)
        motivo_final = _resolver_motivo_segregacao(status_canonico, motivo_segregacao)

        agora_utc = datetime.now(timezone.utc).replace(microsecond=0)
        timestamp_utc_iso = agora_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
        agora_db = agora_utc.replace(tzinfo=None)

        try:
            item.status_disponibilidade = status_canonico
            item.motivo_segregacao = motivo_final
            item.ultima_atualizacao = agora_db
            session.commit()
            session.refresh(item)
        except Exception:
            session.rollback()
            raise

        resp = serialize_disponibilidade(item)
        resp.ultima_atualizacao = timestamp_utc_iso
        return resp


# Alias camelCase solicitado no contrato de domínio
alterarDisponibilidade = alterar_disponibilidade
