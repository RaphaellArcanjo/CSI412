"""Domínio, schemas Pydantic e persistência transacional do cadastro de itens (UC03 - POST /api/itens).

- Contratos JSON alinhados ao ``POST /api/itens`` (request e response ``201 Created``).
- Normalização e validação de domínio (campos obrigatórios, ``quantidade_padrao > 0``,
  ``tipo_item``, ``status_disponibilidade`` e duplicidade de ``codigo_kardex``).
- Persistência transacional atômica com ``rollback`` em caso de falha, vinculando ou
  criando ``Locacao``, ``FichaTecnica``, ``OrdemProducao``, ``Estacao`` e,
  opcionalmente, ``RegistroDivergencia``.
"""

from contextlib import contextmanager
from datetime import datetime, timezone
import re
from typing import Any, Iterator

from pydantic import BaseModel, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

try:
    from .database import SessionLocal
    from .locacao import (
        PERFIL_AUTORIZADO_LOCACAO,
        ErroValidacaoLocacao,
        PermissaoNegadaError,
        RecursoNaoEncontradoError,
        RegistroDivergenciaResponse,
        formatar_endereco,
    )
    from .models import (
        Estacao,
        FerramentaInsumo,
        FichaTecnica,
        Locacao,
        OrdemProducao,
        RegistroDivergencia,
        Usuario,
    )
    from .search import (
        ItemDetalheResponse,
        _ensure_norm_function,
        _formatar_timestamp_utc,
        get_item_by_id,
        normalize_text,
        serialize_item_detalhe,
    )
except ImportError:
    from database import SessionLocal
    from locacao import (
        PERFIL_AUTORIZADO_LOCACAO,
        ErroValidacaoLocacao,
        PermissaoNegadaError,
        RecursoNaoEncontradoError,
        RegistroDivergenciaResponse,
        formatar_endereco,
    )
    from models import (
        Estacao,
        FerramentaInsumo,
        FichaTecnica,
        Locacao,
        OrdemProducao,
        RegistroDivergencia,
        Usuario,
    )
    from search import (
        ItemDetalheResponse,
        _ensure_norm_function,
        _formatar_timestamp_utc,
        get_item_by_id,
        normalize_text,
        serialize_item_detalhe,
    )


TIPOS_ITEM_VALIDOS: dict[str, str] = {
    "ferramenta": "Ferramenta",
    "insumo": "Insumo",
}

STATUS_DISPONIBILIDADE_VALIDOS: dict[str, str] = {
    "disponivel": "Disponível",
    "indisponivel": "Indisponível",
    "segregado": "Segregado",
}


class ErroValidacaoCadastro(ValueError):
    """Lançada quando os dados de cadastro são inválidos ou obrigatórios estão ausentes (HTTP 400)."""

    status_code = 400


class ConflitoCadastroError(ValueError):
    """Lançada quando já existe item cadastrado com o mesmo código Kardex (HTTP 409)."""

    status_code = 409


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
    codigo_kardex: str
    numero: str | None = None
    codigo_ve: str | None = None
    medida_oring: str | None = None
    descricao: str
    tipo_item: str = "Ferramenta"
    quantidade_padrao: int = 1
    status_disponibilidade: str = "Disponível"
    op: str | None = None
    estacao: str | None = None
    locacao: LocacaoCadastroInput
    ficha_tecnica: FichaTecnicaCadastroInput | None = None
    divergencia: DivergenciaCadastroInput | None = None

    @field_validator("quantidade_padrao", mode="before")
    @classmethod
    def _rejeitar_bool_quantidade(cls, valor: Any) -> Any:
        if isinstance(valor, bool):
            raise ValueError("quantidade_padrao deve ser um número inteiro maior que zero.")
        return valor


# Alinhado ao contrato JSON de divergencia_registrada (7 campos padrão UC02/UC03)
DivergenciaCadastroResponse = RegistroDivergenciaResponse


class ItemCadastroResponse(BaseModel):
    item: ItemDetalheResponse
    divergencia_registrada: RegistroDivergenciaResponse | None = None


class OrdemProducaoResponse(BaseModel):
    id: int
    codigo_op: str
    descricao: str | None = None


class EstacaoResponse(BaseModel):
    id: int
    nome: str
    setor: str | None = None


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


def _limpar_texto_opcional(valor: str | None) -> str | None:
    if valor is None:
        return None
    texto = " ".join(valor.strip().split())
    return texto if texto else None


def _limpar_texto_obrigatorio(valor: str | None, nome_campo: str) -> str:
    if valor is None or not isinstance(valor, str) or not valor.strip():
        raise ErroValidacaoCadastro(
            f"O campo obrigatório '{nome_campo}' não pode estar vazio."
        )
    return " ".join(valor.strip().split())


def _normalizar_identificador(valor: str) -> str:
    """Normaliza espaços extras e espaços ao redor de hífens, convertendo para caixa alta."""
    compactado = " ".join(valor.strip().split())
    return re.sub(r"\s*-\s*", "-", compactado).upper()


def _normalizar_identificador_opcional(valor: str | None) -> str | None:
    limpo = _limpar_texto_opcional(valor)
    return _normalizar_identificador(limpo) if limpo is not None else None


def _validar_tipo_item(valor: str | None) -> str:
    if valor is None or not isinstance(valor, str) or not valor.strip():
        raise ErroValidacaoCadastro(
            "O campo 'tipo_item' é obrigatório. Valores aceitos: Ferramenta, Insumo."
        )
    chave = normalize_text(valor)
    canonico = TIPOS_ITEM_VALIDOS.get(chave)
    if canonico is None:
        raise ErroValidacaoCadastro(
            f"tipo_item inválido: '{valor}'. Valores aceitos: Ferramenta, Insumo."
        )
    return canonico


def _validar_status_disponibilidade(valor: str | None) -> str:
    if valor is None or not isinstance(valor, str) or not valor.strip():
        raise ErroValidacaoCadastro(
            "O campo 'status_disponibilidade' é obrigatório. "
            "Valores aceitos: Disponível, Indisponível, Segregado."
        )
    chave = normalize_text(valor)
    canonico = STATUS_DISPONIBILIDADE_VALIDOS.get(chave)
    if canonico is None:
        raise ErroValidacaoCadastro(
            f"status_disponibilidade inválido: '{valor}'. "
            "Valores aceitos: Disponível, Indisponível, Segregado."
        )
    return canonico


def _validar_quantidade_padrao(valor: int) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int) or valor <= 0:
        raise ErroValidacaoCadastro(
            "O campo 'quantidade_padrao' deve ser um número inteiro maior que zero."
        )
    return valor


def _normalizar_coordenada_campo(valor: str | None, nome_campo: str) -> str:
    limpo = _limpar_texto_obrigatorio(valor, nome_campo).strip("-").strip().upper()
    if not normalize_text(limpo):
        raise ErroValidacaoCadastro(
            f"O campo '{nome_campo}' deve conter ao menos um caractere alfanumérico."
        )
    return limpo


def _normalizar_locacao(locacao: LocacaoCadastroInput) -> tuple[str, str, str, str]:
    try:
        armario = _normalizar_coordenada_campo(locacao.armario, "locacao.armario")
        gaveta = _normalizar_coordenada_campo(locacao.gaveta, "locacao.gaveta")
        posicao = _normalizar_coordenada_campo(locacao.posicao, "locacao.posicao")
        endereco_formatado = formatar_endereco(armario, gaveta, posicao)
    except ErroValidacaoLocacao as erro:
        raise ErroValidacaoCadastro(str(erro)) from erro
    return armario, gaveta, posicao, endereco_formatado


def serialize_item_cadastrado(item: FerramentaInsumo) -> ItemDetalheResponse:
    """Serializa o item cadastrado com locação formatada, ficha técnica e ``ultima_atualizacao``."""
    return serialize_item_detalhe(item)


def serialize_divergencia_cadastro(
    registro: RegistroDivergencia,
    usuario_nome: str | None = None,
) -> RegistroDivergenciaResponse:
    """Serializa o registro de divergência criado no cadastro no contrato JSON padrão."""
    return RegistroDivergenciaResponse(
        id=registro.id,
        ferramenta_id=registro.ferramenta_id,
        usuario_id=registro.usuario_id,
        usuario_nome=usuario_nome,
        valor_anterior=registro.valor_anterior,
        valor_novo=registro.valor_novo,
        data_resolucao=_formatar_timestamp_utc(registro.data_resolucao) or "",
    )


def _obter_ou_criar_locacao(
    session: Session,
    armario: str,
    gaveta: str,
    posicao: str,
) -> Locacao:
    stmt = select(Locacao).where(
        Locacao.armario == armario,
        Locacao.gaveta == gaveta,
        Locacao.posicao == posicao,
    )
    locacao = session.scalars(stmt).first()
    if locacao is None:
        locacao = Locacao(armario=armario, gaveta=gaveta, posicao=posicao)
        session.add(locacao)
    return locacao


def _obter_ou_criar_op(session: Session, codigo_op: str | None) -> OrdemProducao | None:
    if codigo_op is None:
        return None
    _ensure_norm_function(session)
    norm_op = normalize_text(codigo_op)
    if not norm_op:
        raise ErroValidacaoCadastro(
            "O campo 'op' deve conter ao menos um caractere alfanumérico."
        )
    stmt = select(OrdemProducao).where(func.gfer_norm(OrdemProducao.codigo_op) == norm_op)
    op_obj = session.scalars(stmt).first()
    if op_obj is None:
        op_obj = OrdemProducao(codigo_op=codigo_op, descricao="OP fictícia")
        session.add(op_obj)
    return op_obj


def _obter_ou_criar_estacao(session: Session, nome_estacao: str | None) -> Estacao | None:
    if nome_estacao is None:
        return None
    _ensure_norm_function(session)
    norm_estacao = normalize_text(nome_estacao)
    if not norm_estacao:
        raise ErroValidacaoCadastro(
            "O campo 'estacao' deve conter ao menos um caractere alfanumérico."
        )
    stmt = select(Estacao).where(func.gfer_norm(Estacao.nome) == norm_estacao)
    estacao_obj = session.scalars(stmt).first()
    if estacao_obj is None:
        setor = nome_estacao.rsplit(" ", 1)[0]
        estacao_obj = Estacao(nome=nome_estacao, setor=setor)
        session.add(estacao_obj)
    return estacao_obj


def cadastrar_ferramenta_insumo(
    dados: ItemCadastroRequest,
    db: Session | None = None,
) -> ItemCadastroResponse:
    """Valida, normaliza e persiste atomicamente um novo item no catálogo (UC03).

    Regras aplicadas:
    1. Valida existência do usuário (``usuario_id``) e exige perfil ``'Ferramenteiro'``.
    2. Normaliza e valida campos obrigatórios, ``quantidade_padrao > 0``, ``tipo_item``,
       ``status_disponibilidade`` e endereço de locação via ``formatar_endereco``.
    3. Impede duplicidade de ``codigo_kardex`` (case-insensitive / normalizado) com ``409``.
    4. Em uma única transação com ``rollback`` em caso de erro, cria ``FerramentaInsumo``,
       associa/cria ``Locacao``, ``FichaTecnica``, ``OrdemProducao`` e ``Estacao``, e
       opcionalmente insere ``RegistroDivergencia`` quando ``divergencia.registrar`` for ``True``.
    """
    with _obter_sessao(db) as session:
        usuario = session.get(Usuario, dados.usuario_id)
        if usuario is None:
            raise RecursoNaoEncontradoError(
                f"Usuário com id '{dados.usuario_id}' não encontrado."
            )

        perfil_normalizado = (usuario.perfil or "").strip().casefold()
        if perfil_normalizado != PERFIL_AUTORIZADO_LOCACAO:
            raise PermissaoNegadaError(
                "Permissão negada: apenas usuários com perfil 'Ferramenteiro' podem cadastrar itens."
            )

        codigo_kardex = _normalizar_identificador(
            _limpar_texto_obrigatorio(dados.codigo_kardex, "codigo_kardex")
        )
        descricao = _limpar_texto_obrigatorio(dados.descricao, "descricao")
        numero = _limpar_texto_opcional(dados.numero)
        codigo_ve = _normalizar_identificador_opcional(dados.codigo_ve)
        medida_oring = _limpar_texto_opcional(dados.medida_oring)
        tipo_item = _validar_tipo_item(dados.tipo_item)
        quantidade_padrao = _validar_quantidade_padrao(dados.quantidade_padrao)
        status_disponibilidade = _validar_status_disponibilidade(dados.status_disponibilidade)
        codigo_op = _normalizar_identificador_opcional(dados.op)
        nome_estacao = _limpar_texto_opcional(dados.estacao)
        armario, gaveta, posicao, endereco_formatado = _normalizar_locacao(dados.locacao)

        ficha_in = dados.ficha_tecnica
        especificacoes_medidas = (
            _limpar_texto_opcional(ficha_in.especificacoes_medidas)
            if ficha_in is not None
            else None
        )
        url_imagem_ilustrativa = (
            _limpar_texto_opcional(ficha_in.url_imagem_ilustrativa)
            if ficha_in is not None
            else None
        )
        observacoes_preparacao = (
            _limpar_texto_opcional(ficha_in.observacoes_preparacao)
            if ficha_in is not None
            else None
        )

        registrar_divergencia = bool(dados.divergencia and dados.divergencia.registrar)
        observacao_divergencia = (
            _limpar_texto_opcional(dados.divergencia.observacao)
            if dados.divergencia is not None
            else None
        )

        _ensure_norm_function(session)
        kardex_norm = normalize_text(codigo_kardex)
        if not kardex_norm:
            raise ErroValidacaoCadastro(
                "O campo 'codigo_kardex' deve conter ao menos um caractere alfanumérico."
            )

        duplicado_id = session.scalar(
            select(FerramentaInsumo.id).where(
                func.gfer_norm(FerramentaInsumo.codigo_kardex) == kardex_norm
            )
        )
        if duplicado_id is not None:
            raise ConflitoCadastroError(
                f"Já existe um item cadastrado com o código Kardex '{codigo_kardex}'."
            )

        agora_utc = datetime.now(timezone.utc).replace(microsecond=0)
        timestamp_utc_iso = agora_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
        agora_db = agora_utc.replace(tzinfo=None)

        registro_divergencia: RegistroDivergencia | None = None
        try:
            locacao_obj = _obter_ou_criar_locacao(session, armario, gaveta, posicao)
            op_obj = _obter_ou_criar_op(session, codigo_op)
            estacao_obj = _obter_ou_criar_estacao(session, nome_estacao)

            ficha_obj = FichaTecnica(
                quantidade_padrao=quantidade_padrao,
                especificacoes_medidas=especificacoes_medidas,
                url_imagem_ilustrativa=url_imagem_ilustrativa,
                observacoes_preparacao=observacoes_preparacao,
                imagem_url=url_imagem_ilustrativa,
                observacoes_tecnicas=observacoes_preparacao,
            )

            novo_item = FerramentaInsumo(
                codigo_kardex=codigo_kardex,
                numero=numero,
                codigo_ve=codigo_ve,
                medida_oring=medida_oring,
                descricao=descricao,
                tipo_item=tipo_item,
                status_disponibilidade=status_disponibilidade,
                ultima_atualizacao=agora_db,
                locacao=locacao_obj,
                ordem_producao=op_obj,
                estacao=estacao_obj,
                ficha_tecnica=ficha_obj,
            )
            session.add(novo_item)
            session.flush()

            if registrar_divergencia:
                registro_divergencia = RegistroDivergencia(
                    ferramenta_id=novo_item.id,
                    usuario_id=usuario.id,
                    valor_anterior=None,
                    valor_novo=endereco_formatado,
                    observacao=observacao_divergencia,
                    data_resolucao=agora_db,
                )
                session.add(registro_divergencia)

            session.commit()
        except Exception:
            session.rollback()
            raise

        item_salvo = get_item_by_id(db=session, item_id=novo_item.id)
        assert item_salvo is not None

        item_resp = serialize_item_cadastrado(item_salvo)
        item_resp.ultima_atualizacao = timestamp_utc_iso

        divergencia_resp: RegistroDivergenciaResponse | None = None
        if registro_divergencia is not None:
            session.refresh(registro_divergencia)
            divergencia_resp = serialize_divergencia_cadastro(
                registro_divergencia,
                usuario_nome=usuario.nome,
            )

        return ItemCadastroResponse(
            item=item_resp,
            divergencia_registrada=divergencia_resp,
        )


def listar_ordens_producao(db: Session) -> list[OrdemProducaoResponse]:
    """Retorna todas as ordens de produção cadastradas ordenadas por código."""
    stmt = select(OrdemProducao).order_by(OrdemProducao.codigo_op)
    ops = db.scalars(stmt).all()
    return [
        OrdemProducaoResponse(id=op.id, codigo_op=op.codigo_op, descricao=op.descricao)
        for op in ops
    ]


def listar_estacoes(db: Session) -> list[EstacaoResponse]:
    """Retorna todas as estações cadastradas ordenadas por nome."""
    stmt = select(Estacao).order_by(Estacao.nome)
    estacoes = db.scalars(stmt).all()
    return [
        EstacaoResponse(id=est.id, nome=est.nome, setor=est.setor)
        for est in estacoes
    ]
