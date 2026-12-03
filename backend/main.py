from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

try:
    from .database import get_db, init_db
    from .locacao import (
        LocacaoUpdateRequest,
        LocacaoUpdateResponse,
        RegistroDivergenciaResponse,
        atualizar_coordenada,
        formatar_endereco,  # noqa: F401
        listar_divergencias_item,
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
    from database import get_db, init_db
    from locacao import (
        LocacaoUpdateRequest,
        LocacaoUpdateResponse,
        RegistroDivergenciaResponse,
        atualizar_coordenada,
        formatar_endereco,  # noqa: F401
        listar_divergencias_item,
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
    description="API de busca normalizada (UC01) e consulta de ficha técnica de ferramentas e insumos.",
    version="1.0.0",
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
@app.get("/busca", response_model=list[ItemResponse], tags=["Catálogo e Busca"])
def listar_ou_buscar_itens(
    q: str | None = Query(
        default=None,
        description="Termo de busca (OP, estação, locação, Kardex, número, código VE, medida O-ring ou descrição)",
    ),
    limit: int = Query(default=100, ge=1, le=500, description="Limite de resultados"),
    offset: int = Query(default=0, ge=0, description="Deslocamento para paginação"),
    db: Session = Depends(get_db),
) -> list[ItemResponse]:
    itens = search_items(db=db, q=q, limit=limit, offset=offset)
    return [serialize_item(item) for item in itens]


@app.get("/itens/{item_id}", response_model=ItemDetalheResponse, tags=["Ficha Técnica"])
@app.get(
    "/itens/{item_id}/ficha",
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
    "/api/itens/{item_id}/locacao",
    response_model=LocacaoUpdateResponse,
    tags=["Locação e Divergências (UC02)"],
)
def atualizar_locacao_item(
    item_id: int,
    dados: LocacaoUpdateRequest,
    db: Session = Depends(get_db),
) -> LocacaoUpdateResponse:
    """Esqueleto de atualização de locação física (UC02) e registro de divergência."""
    # TODO (Incremento 2 - UC02): concluir validação de coordenadas e persistência no banco.
    resultado = atualizar_coordenada(db=db, item_id=item_id, dados=dados)
    if resultado is None:
        raise HTTPException(status_code=404, detail="Item não encontrado.")
    return resultado


@app.get(
    "/api/itens/{item_id}/divergencias",
    response_model=list[RegistroDivergenciaResponse],
    tags=["Locação e Divergências (UC02)"],
)
def obter_divergencias_item(
    item_id: int,
    db: Session = Depends(get_db),
) -> list[RegistroDivergenciaResponse]:
    """Esqueleto de consulta do histórico de divergências de locação de um item."""
    # TODO (Incremento 2): consultar histórico persistido em RegistroDivergencia.
    divergencias = listar_divergencias_item(db=db, item_id=item_id)
    if divergencias is None:
        raise HTTPException(status_code=404, detail="Item não encontrado.")
    return divergencias
