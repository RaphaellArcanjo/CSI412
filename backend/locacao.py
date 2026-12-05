"""Regras de domínio do Incremento 2 (UC02 e Registro de Divergências).

Implementa a validação e formatação de endereço físico (``formatar_endereco``),
a atualização transacional de coordenadas com verificação de perfil
``Ferramenteiro`` e registro opcional de divergência (``atualizar_coordenada``),
e a listagem histórica de divergências por item (``listar_divergencias``).
"""

from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from pydantic import BaseModel, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

try:
    from .database import SessionLocal
    from .models import FerramentaInsumo, Locacao, RegistroDivergencia, Usuario
    from .search import (
        ItemResponse,
        LocacaoResponse,
        _base_item_dict,
        get_item_by_id,
    )
except ImportError:
    from database import SessionLocal
    from models import FerramentaInsumo, Locacao, RegistroDivergencia, Usuario
    from search import (
        ItemResponse,
        LocacaoResponse,
        _base_item_dict,
        get_item_by_id,
    )


PERFIL_AUTORIZADO_LOCACAO = "ferramenteiro"


class ErroValidacaoLocacao(ValueError):
    """Lançada quando armário, gaveta ou posição estão vazios ou inválidos."""


class RecursoNaoEncontradoError(LookupError):
    """Lançada quando o usuário ou o item/ferramenta não é encontrado no banco."""


class PermissaoNegadaError(PermissionError):
    """Lançada quando o usuário não possui perfil autorizado ('Ferramenteiro')."""


class UsuarioResponse(BaseModel):
    id: int
    nome: str
    matricula: str | None = None
    perfil: str | None = None


class LocacaoFormatadaResponse(LocacaoResponse):
    endereco_formatado: str


class ItemLocacaoResponse(ItemResponse):
    locacao: LocacaoFormatadaResponse | None = None
    ultima_atualizacao: str | None = None


class CoordenadasLocacaoInput(BaseModel):
    armario: str
    gaveta: str
    posicao: str


class LocacaoUpdateRequest(BaseModel):
    usuario_id: int
    locacao: CoordenadasLocacaoInput
    registrar_divergencia: bool = False

    @model_validator(mode="before")
    @classmethod
    def _aceitar_coordenadas_planas(cls, dados: Any) -> Any:
        if isinstance(dados, dict) and "locacao" not in dados:
            if all(campo in dados for campo in ("armario", "gaveta", "posicao")):
                copia = dict(dados)
                copia["locacao"] = {
                    "armario": copia.pop("armario"),
                    "gaveta": copia.pop("gaveta"),
                    "posicao": copia.pop("posicao"),
                }
                return copia
        return dados


class RegistroDivergenciaResponse(BaseModel):
    id: int
    ferramenta_id: int
    usuario_id: int | None = None
    usuario_nome: str | None = None
    valor_anterior: str | None = None
    valor_novo: str
    data_resolucao: str


class LocacaoUpdateResponse(BaseModel):
    item: ItemLocacaoResponse
    divergencia_registrada: RegistroDivergenciaResponse | None = None


# Aliases semânticos em português para facilitar importação entre módulos
AtualizacaoLocacaoRequest = LocacaoUpdateRequest
AtualizacaoLocacaoResponse = LocacaoUpdateResponse


@contextmanager
def _obter_sessao(db: Session | None) -> Iterator[Session]:
    """Reutiliza a sessão recebida ou abre uma sessão própria a partir de ``SessionLocal``."""
    if db is not None:
        yield db
        return

    nova_sessao = SessionLocal()
    try:
        yield nova_sessao
    finally:
        nova_sessao.close()


def formatar_timestamp_utc(valor: datetime | str | None) -> str | None:
    """Converte um ``datetime`` (UTC) ou string ISO para UTC ISO-8601 com sufixo ``Z``."""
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


def _validar_e_limpar_coordenadas(
    armario: str | None,
    gaveta: str | None,
    posicao: str | None,
) -> tuple[str, str, str]:
    """Normaliza espaços (``strip``) e valida que nenhum campo de locação esteja vazio."""
    campos = (
        ("armario", armario),
        ("gaveta", gaveta),
        ("posicao", posicao),
    )
    vazios = [
        nome
        for nome, valor in campos
        if valor is None or not isinstance(valor, str) or not valor.strip()
    ]
    if vazios:
        raise ErroValidacaoLocacao(
            f"Os campos de locação não podem estar vazios: {', '.join(vazios)}."
        )

    return armario.strip(), gaveta.strip(), posicao.strip()  # type: ignore[union-attr]


def formatar_endereco(armario: str, gaveta: str, posicao: str) -> str:
    """Normaliza espaços e formata no padrão ``'{armario}-{gaveta}-{posicao}'`` (ex.: ``'A2-G01-P04'``)."""
    armario_limpo, gaveta_limpa, posicao_limpa = _validar_e_limpar_coordenadas(
        armario, gaveta, posicao
    )
    return f"{armario_limpo}-{gaveta_limpa}-{posicao_limpa}"


def serialize_item_locacao(item: FerramentaInsumo) -> ItemLocacaoResponse:
    """Serializa o item com ``locacao.endereco_formatado`` e ``ultima_atualizacao`` em ISO-8601 UTC."""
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
    data["ultima_atualizacao"] = formatar_timestamp_utc(item.ultima_atualizacao)
    return ItemLocacaoResponse(**data)


def atualizar_coordenada(
    ferramenta_id: int,
    armario: str | None = None,
    gaveta: str | None = None,
    posicao: str | None = None,
    usuario_id: int | None = None,
    registrar_divergencia: bool = False,
    db: Session | None = None,
    dados: LocacaoUpdateRequest | None = None,
) -> LocacaoUpdateResponse:
    """Atualiza a locação física de uma ferramenta (UC02) e registra divergência opcionalmente.

    Regras aplicadas:
    1. Valida existência do usuário (``usuario_id``) e exige perfil ``'Ferramenteiro'``.
    2. Valida existência da ferramenta/insumo (``ferramenta_id``).
    3. Captura ``valor_anterior`` formatado antes da alteração e valida ``valor_novo``.
    4. Atualiza a locação e ``ultima_atualizacao`` (UTC ISO-8601 com sufixo ``Z``).
    5. Se ``registrar_divergencia`` for ``True``, grava em ``RegistroDivergencia`` e retorna
       os dados completos da divergência (incluindo ``usuario_nome``); caso contrário, ``None``.
    """
    if dados is not None:
        armario = dados.locacao.armario
        gaveta = dados.locacao.gaveta
        posicao = dados.locacao.posicao
        usuario_id = dados.usuario_id
        registrar_divergencia = dados.registrar_divergencia

    with _obter_sessao(db) as session:
        usuario = session.get(Usuario, usuario_id) if usuario_id is not None else None
        if usuario is None:
            raise RecursoNaoEncontradoError(
                f"Usuário com id '{usuario_id}' não encontrado."
            )

        perfil_normalizado = (usuario.perfil or "").strip().casefold()
        if perfil_normalizado != PERFIL_AUTORIZADO_LOCACAO:
            raise PermissaoNegadaError(
                "Permissão negada: apenas usuários com perfil 'Ferramenteiro' podem atualizar a locação."
            )

        item = get_item_by_id(db=session, item_id=ferramenta_id)
        if item is None:
            raise RecursoNaoEncontradoError(
                f"Item/ferramenta com id '{ferramenta_id}' não encontrado."
            )

        valor_anterior = (
            formatar_endereco(
                item.locacao.armario,
                item.locacao.gaveta,
                item.locacao.posicao,
            )
            if item.locacao is not None
            else None
        )

        armario_limpo, gaveta_limpa, posicao_limpa = _validar_e_limpar_coordenadas(
            armario, gaveta, posicao
        )
        valor_novo = formatar_endereco(armario_limpo, gaveta_limpa, posicao_limpa)

        agora_utc = datetime.now(timezone.utc).replace(microsecond=0)
        timestamp_utc_iso = agora_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
        agora_db = agora_utc.replace(tzinfo=None)

        stmt_locacao = select(Locacao).where(
            Locacao.armario == armario_limpo,
            Locacao.gaveta == gaveta_limpa,
            Locacao.posicao == posicao_limpa,
        )
        locacao_destino = session.scalars(stmt_locacao).first()
        if locacao_destino is None:
            locacao_destino = Locacao(
                armario=armario_limpo,
                gaveta=gaveta_limpa,
                posicao=posicao_limpa,
            )
            session.add(locacao_destino)

        item.locacao = locacao_destino
        item.ultima_atualizacao = agora_db

        registro_divergencia: RegistroDivergencia | None = None
        if registrar_divergencia:
            registro_divergencia = RegistroDivergencia(
                ferramenta_id=item.id,
                usuario_id=usuario.id,
                valor_anterior=valor_anterior,
                valor_novo=valor_novo,
                data_resolucao=agora_db,
            )
            session.add(registro_divergencia)

        session.commit()

        item_atualizado = get_item_by_id(db=session, item_id=item.id)
        assert item_atualizado is not None

        divergencia_resp: RegistroDivergenciaResponse | None = None
        if registro_divergencia is not None:
            session.refresh(registro_divergencia)
            divergencia_resp = RegistroDivergenciaResponse(
                id=registro_divergencia.id,
                ferramenta_id=registro_divergencia.ferramenta_id,
                usuario_id=registro_divergencia.usuario_id,
                usuario_nome=usuario.nome,
                valor_anterior=registro_divergencia.valor_anterior,
                valor_novo=registro_divergencia.valor_novo,
                data_resolucao=timestamp_utc_iso,
            )

        item_resp = serialize_item_locacao(item_atualizado)
        item_resp.ultima_atualizacao = timestamp_utc_iso

        return LocacaoUpdateResponse(
            item=item_resp,
            divergencia_registrada=divergencia_resp,
        )


def listar_divergencias(
    ferramenta_id: int,
    db: Session | None = None,
) -> list[RegistroDivergenciaResponse]:
    """Lista as divergências registradas para ``ferramenta_id`` do mais recente ao mais antigo."""
    with _obter_sessao(db) as session:
        existe_item = session.scalar(
            select(FerramentaInsumo.id).where(FerramentaInsumo.id == ferramenta_id)
        )
        if existe_item is None:
            raise RecursoNaoEncontradoError(
                f"Item/ferramenta com id '{ferramenta_id}' não encontrado."
            )

        stmt = (
            select(RegistroDivergencia, Usuario.nome.label("usuario_nome"))
            .outerjoin(Usuario, RegistroDivergencia.usuario_id == Usuario.id)
            .where(RegistroDivergencia.ferramenta_id == ferramenta_id)
            .order_by(RegistroDivergencia.id.desc())
        )
        registros = session.execute(stmt).all()

        return [
            RegistroDivergenciaResponse(
                id=reg.id,
                ferramenta_id=reg.ferramenta_id,
                usuario_id=reg.usuario_id,
                usuario_nome=usuario_nome,
                valor_anterior=reg.valor_anterior,
                valor_novo=reg.valor_novo,
                data_resolucao=formatar_timestamp_utc(reg.data_resolucao) or "",
            )
            for reg, usuario_nome in registros
        ]


# Alias de compatibilidade com o esqueleto inicial
listar_divergencias_item = listar_divergencias
