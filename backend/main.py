from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

try:
    from .cadastro import (
        ConflitoCadastroError,
        ErroValidacaoCadastro,
        EstacaoResponse,
        ItemCadastroRequest,
        ItemCadastroResponse,
        OrdemProducaoResponse,
        cadastrar_ferramenta_insumo,
        listar_estacoes,
        listar_ordens_producao,
    )
    from .database import get_db, init_db
    from .disponibilidade import (
        DisponibilidadeUpdateRequest,
        DisponibilidadeUpdateResponse,
        ErroValidacaoDisponibilidade,
        alterar_disponibilidade,
    )
    from .favoritos_historico import (
        ErroValidacaoFavoritoHistorico,
        FavoritoRequest,
        FavoritoResponse,
        HistoricoBuscaResponse,
        LIMITE_PADRAO_HISTORICO,
        alternar_favorito,
        favoritar_item,
        listar_favoritos,
        listar_historico_buscas,
        remover_favorito,
    )
    from .locacao import (
        ErroValidacaoLocacao,
        LocacaoUpdateRequest,
        LocacaoUpdateResponse,
        PermissaoNegadaError,
        RecursoNaoEncontradoError,
        RegistroDivergenciaResponse,
        atualizar_coordenada,
        formatar_endereco,  # noqa: F401
        listar_divergencias,
    )
    from .search import (
        ItemDetalheResponse,
        ItemResponse,
        get_item_by_id,
        search_items,
        serialize_item,
        serialize_item_detalhe,
    )
except ImportError:
    from cadastro import (
        ConflitoCadastroError,
        ErroValidacaoCadastro,
        EstacaoResponse,
        ItemCadastroRequest,
        ItemCadastroResponse,
        OrdemProducaoResponse,
        cadastrar_ferramenta_insumo,
        listar_estacoes,
        listar_ordens_producao,
    )
    from database import get_db, init_db
    from disponibilidade import (
        DisponibilidadeUpdateRequest,
        DisponibilidadeUpdateResponse,
        ErroValidacaoDisponibilidade,
        alterar_disponibilidade,
    )
    from favoritos_historico import (
        ErroValidacaoFavoritoHistorico,
        FavoritoRequest,
        FavoritoResponse,
        HistoricoBuscaResponse,
        LIMITE_PADRAO_HISTORICO,
        alternar_favorito,
        favoritar_item,
        listar_favoritos,
        listar_historico_buscas,
        remover_favorito,
    )
    from locacao import (
        ErroValidacaoLocacao,
        LocacaoUpdateRequest,
        LocacaoUpdateResponse,
        PermissaoNegadaError,
        RecursoNaoEncontradoError,
        RegistroDivergenciaResponse,
        atualizar_coordenada,
        formatar_endereco,  # noqa: F401
        listar_divergencias,
    )
    from search import (
        ItemDetalheResponse,
        ItemResponse,
        get_item_by_id,
        search_items,
        serialize_item,
        serialize_item_detalhe,
    )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Consultor de Ferramentas GFER - API",
    description=(
        "API de busca normalizada com rastreabilidade (UC01), ficha técnica, "
        "atualização de locação com registro de divergências (UC02), cadastro de "
        "itens (UC03), gestão de disponibilidade/segregação (UC04) e favoritos/"
        "histórico recente de buscas (UC05) usando dados fictícios."
    ),
    version="5.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["Sistema"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/itens", response_model=list[ItemResponse], tags=["Catálogo e Busca"])
@app.get("/api/itens", response_model=list[ItemResponse], tags=["Catálogo e Busca"])
@app.get("/busca", response_model=list[ItemResponse], tags=["Catálogo e Busca"])
def listar_ou_buscar_itens(
    q: str | None = Query(
        default=None,
        description="Termo de busca (OP, estação, locação, Kardex, número, código VE, medida O-ring ou descrição)",
    ),
    limit: int = Query(default=100, ge=1, le=500, description="Limite de resultados"),
    offset: int = Query(default=0, ge=0, description="Deslocamento para paginação"),
    usuario_id: int | None = Query(
        default=None,
        description="ID opcional do usuário para registrar a busca no histórico recente (UC05)",
    ),
    db: Session = Depends(get_db),
) -> list[ItemResponse]:
    itens = search_items(
        db=db,
        q=q,
        limit=limit,
        offset=offset,
        usuario_id=usuario_id,
    )
    return [serialize_item(item) for item in itens]


@app.get("/itens/{item_id}", response_model=ItemDetalheResponse, tags=["Ficha Técnica"])
@app.get("/api/itens/{item_id}", response_model=ItemDetalheResponse, tags=["Ficha Técnica"])
@app.get(
    "/itens/{item_id}/ficha",
    response_model=ItemDetalheResponse,
    tags=["Ficha Técnica"],
)
@app.get(
    "/api/itens/{item_id}/ficha",
    response_model=ItemDetalheResponse,
    tags=["Ficha Técnica"],
)
def obter_item_detalhe(
    item_id: int,
    db: Session = Depends(get_db),
) -> ItemDetalheResponse:
    item = get_item_by_id(db=db, item_id=item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Item não encontrado.")
    return serialize_item_detalhe(item)


@app.patch(
    "/api/itens/{id}/locacao",
    response_model=LocacaoUpdateResponse,
    tags=["Locação e Divergências (UC02)"],
)
def atualizar_locacao_item(
    id: int,
    dados: LocacaoUpdateRequest,
    db: Session = Depends(get_db),
) -> LocacaoUpdateResponse:
    """Atualiza a locação física de uma ferramenta (UC02) e registra divergência opcionalmente."""
    try:
        return atualizar_coordenada(ferramenta_id=id, dados=dados, db=db)
    except RecursoNaoEncontradoError as erro:
        raise HTTPException(status_code=404, detail=str(erro)) from erro
    except PermissaoNegadaError as erro:
        raise HTTPException(status_code=403, detail=str(erro)) from erro
    except ErroValidacaoLocacao as erro:
        raise HTTPException(status_code=400, detail=str(erro)) from erro


@app.get(
    "/api/itens/{id}/divergencias",
    response_model=list[RegistroDivergenciaResponse],
    tags=["Locação e Divergências (UC02)"],
)
def obter_divergencias_item(
    id: int,
    db: Session = Depends(get_db),
) -> list[RegistroDivergenciaResponse]:
    """Retorna o histórico de divergências de locação registradas para um item."""
    try:
        return listar_divergencias(ferramenta_id=id, db=db)
    except RecursoNaoEncontradoError as erro:
        raise HTTPException(status_code=404, detail=str(erro)) from erro


@app.post(
    "/api/itens",
    response_model=ItemCadastroResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Cadastro de Itens (UC03)"],
)
def criar_item(
    dados: ItemCadastroRequest,
    db: Session = Depends(get_db),
) -> ItemCadastroResponse:
    """Cadastra uma nova ferramenta ou insumo no catálogo (UC03)."""
    try:
        return cadastrar_ferramenta_insumo(dados=dados, db=db)
    except RecursoNaoEncontradoError as erro:
        raise HTTPException(status_code=404, detail=str(erro)) from erro
    except PermissaoNegadaError as erro:
        raise HTTPException(status_code=403, detail=str(erro)) from erro
    except ConflitoCadastroError as erro:
        raise HTTPException(status_code=409, detail=str(erro)) from erro
    except ErroValidacaoCadastro as erro:
        raise HTTPException(status_code=400, detail=str(erro)) from erro


@app.get(
    "/api/ops",
    response_model=list[OrdemProducaoResponse],
    tags=["Cadastro de Itens (UC03)"],
)
def obter_ordens_producao(
    db: Session = Depends(get_db),
) -> list[OrdemProducaoResponse]:
    """Lista as ordens de produção existentes para apoio ao formulário de cadastro."""
    return listar_ordens_producao(db=db)


@app.get(
    "/api/estacoes",
    response_model=list[EstacaoResponse],
    tags=["Cadastro de Itens (UC03)"],
)
def obter_estacoes(
    db: Session = Depends(get_db),
) -> list[EstacaoResponse]:
    """Lista as estações existentes para apoio ao formulário de cadastro."""
    return listar_estacoes(db=db)


@app.patch(
    "/api/itens/{item_id}/disponibilidade",
    response_model=DisponibilidadeUpdateResponse,
    tags=["Disponibilidade e Segregação (UC04)"],
)
@app.patch(
    "/itens/{item_id}/disponibilidade",
    response_model=DisponibilidadeUpdateResponse,
    tags=["Disponibilidade e Segregação (UC04)"],
)
def atualizar_disponibilidade_item(
    item_id: int,
    dados: DisponibilidadeUpdateRequest,
    db: Session = Depends(get_db),
) -> DisponibilidadeUpdateResponse:
    """Atualiza o status de disponibilidade e o motivo de segregação de um item (UC04)."""
    try:
        return alterar_disponibilidade(item_id=item_id, dados=dados, db=db)
    except RecursoNaoEncontradoError as erro:
        raise HTTPException(status_code=404, detail=str(erro)) from erro
    except PermissaoNegadaError as erro:
        raise HTTPException(status_code=403, detail=str(erro)) from erro
    except ErroValidacaoDisponibilidade as erro:
        raise HTTPException(status_code=400, detail=str(erro)) from erro


@app.get(
    "/api/favoritos",
    response_model=list[FavoritoResponse],
    tags=["Favoritos e Histórico (UC05)"],
)
@app.get(
    "/favoritos",
    response_model=list[FavoritoResponse],
    tags=["Favoritos e Histórico (UC05)"],
)
def obter_favoritos_usuario(
    usuario_id: int = Query(..., description="ID do usuário para listar favoritos"),
    db: Session = Depends(get_db),
) -> list[FavoritoResponse]:
    """Lista os itens favoritados por um usuário ordenados do mais recente ao mais antigo (UC05)."""
    try:
        return listar_favoritos(db=db, usuario_id=usuario_id)
    except RecursoNaoEncontradoError as erro:
        raise HTTPException(status_code=404, detail=str(erro)) from erro
    except ErroValidacaoFavoritoHistorico as erro:
        raise HTTPException(status_code=400, detail=str(erro)) from erro


@app.post(
    "/api/favoritos",
    response_model=FavoritoResponse,
    tags=["Favoritos e Histórico (UC05)"],
)
@app.post(
    "/favoritos",
    response_model=FavoritoResponse,
    tags=["Favoritos e Histórico (UC05)"],
)
def adicionar_favorito(
    dados: FavoritoRequest,
    db: Session = Depends(get_db),
) -> FavoritoResponse:
    """Adiciona um item aos favoritos do usuário de forma idempotente (UC05)."""
    try:
        return favoritar_item(
            db=db,
            usuario_id=dados.usuario_id,
            item_id=dados.item_id,
        )
    except RecursoNaoEncontradoError as erro:
        raise HTTPException(status_code=404, detail=str(erro)) from erro
    except ErroValidacaoFavoritoHistorico as erro:
        raise HTTPException(status_code=400, detail=str(erro)) from erro


@app.post(
    "/api/favoritos/alternar",
    response_model=FavoritoResponse,
    tags=["Favoritos e Histórico (UC05)"],
)
@app.post(
    "/favoritos/alternar",
    response_model=FavoritoResponse,
    tags=["Favoritos e Histórico (UC05)"],
)
def alternar_favorito_item(
    dados: FavoritoRequest,
    db: Session = Depends(get_db),
) -> FavoritoResponse:
    """Alterna o estado de favorito de um item para o usuário (UC05)."""
    try:
        return alternar_favorito(
            db=db,
            usuario_id=dados.usuario_id,
            item_id=dados.item_id,
        )
    except RecursoNaoEncontradoError as erro:
        raise HTTPException(status_code=404, detail=str(erro)) from erro
    except ErroValidacaoFavoritoHistorico as erro:
        raise HTTPException(status_code=400, detail=str(erro)) from erro


@app.delete(
    "/api/favoritos/{item_id}",
    response_model=FavoritoResponse,
    tags=["Favoritos e Histórico (UC05)"],
)
@app.delete(
    "/favoritos/{item_id}",
    response_model=FavoritoResponse,
    tags=["Favoritos e Histórico (UC05)"],
)
def excluir_favorito(
    item_id: int,
    usuario_id: int = Query(..., description="ID do usuário dono do favorito"),
    db: Session = Depends(get_db),
) -> FavoritoResponse:
    """Remove um item dos favoritos do usuário de forma idempotente (UC05)."""
    try:
        return remover_favorito(
            db=db,
            usuario_id=usuario_id,
            item_id=item_id,
        )
    except RecursoNaoEncontradoError as erro:
        raise HTTPException(status_code=404, detail=str(erro)) from erro
    except ErroValidacaoFavoritoHistorico as erro:
        raise HTTPException(status_code=400, detail=str(erro)) from erro


@app.get(
    "/api/historico-buscas",
    response_model=list[HistoricoBuscaResponse],
    tags=["Favoritos e Histórico (UC05)"],
)
@app.get(
    "/historico-buscas",
    response_model=list[HistoricoBuscaResponse],
    tags=["Favoritos e Histórico (UC05)"],
)
def obter_historico_buscas_usuario(
    usuario_id: int = Query(..., description="ID do usuário para consultar histórico recente"),
    limite: int = Query(
        default=LIMITE_PADRAO_HISTORICO,
        description="Quantidade máxima de buscas recentes retornadas (1 a 50)",
    ),
    db: Session = Depends(get_db),
) -> list[HistoricoBuscaResponse]:
    """Retorna o histórico recente de buscas de um usuário ordenado da mais recente para a mais antiga (UC05)."""
    try:
        return listar_historico_buscas(
            db=db,
            usuario_id=usuario_id,
            limite=limite,
        )
    except RecursoNaoEncontradoError as erro:
        raise HTTPException(status_code=404, detail=str(erro)) from erro
    except ErroValidacaoFavoritoHistorico as erro:
        raise HTTPException(status_code=400, detail=str(erro)) from erro
