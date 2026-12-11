"""Testes do Incremento 5: favoritos, histórico recente e rastreabilidade de buscas (UC05 + <<include>> UC01).

Contratos combinados pelo grupo:
- GET    /api/favoritos?usuario_id=1
- POST   /api/favoritos            body {"usuario_id": 1, "item_id": 19}
- POST   /api/favoritos/alternar   body {"usuario_id": 1, "item_id": 19}
- DELETE /api/favoritos/{item_id}?usuario_id=1
- GET    /busca?q=...&usuario_id=1 (registra automaticamente em historico_buscas)
- GET    /api/historico-buscas?usuario_id=1&limite=10

Cobertura:
- Favoritar, desfavoritar, alternar e listar favoritos por usuário (Ferramenteiro e Consulta).
- Idempotência e isolamento entre usuários.
- Registro automático de buscas (<<include>> do UC01), incluindo 0 resultados, filtros e timestamp UTC.
- Busca anônima ou com usuario_id inexistente não quebra o UC01 nem polui históricos.
- Reabertura de buscas pelo histórico e reabertura de fichas pelos favoritos.
- Validações (400/422) e recursos inexistentes (404).
- Dados iniciais de favoritos e buscas no seed.
"""

import copy
import re
from datetime import datetime, timedelta, timezone

import pytest
import seed

FERRAMENTEIRO_ID = 1
CONSULTA_ID = 2
FERRAMENTEIRO_APOIO_ID = 3

ISO_UTC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")

CAMPOS_FAVORITO = {"id", "usuario_id", "item_id", "favoritado", "criado_em", "item"}
CAMPOS_HISTORICO = {
    "id",
    "usuario_id",
    "termo_busca",
    "filtros",
    "total_resultados",
    "consultado_em",
}


def listar_favoritos(client, usuario_id: int, rota: str = "/api/favoritos") -> list[dict]:
    resp = client.get(rota, params={"usuario_id": usuario_id})
    assert resp.status_code == 200, resp.text
    return resp.json()


def listar_historico(
    client,
    usuario_id: int,
    limite: int | None = None,
    rota: str = "/api/historico-buscas",
) -> list[dict]:
    params = {"usuario_id": usuario_id}
    if limite is not None:
        params["limite"] = limite
    resp = client.get(rota, params=params)
    assert resp.status_code == 200, resp.text
    return resp.json()


def agora_utc() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def parse_iso(valor: str) -> datetime:
    return datetime.fromisoformat(valor.replace("Z", "+00:00"))


# --------------------------------------------------------------------------- #
# Favoritos: favoritar, desfavoritar, alternar e listar (UC05)
# --------------------------------------------------------------------------- #

def test_favoritar_item_retorna_contrato_e_aparece_na_lista(client_isolado):
    antes = agora_utc()
    resp = client_isolado.post("/api/favoritos", json={"usuario_id": FERRAMENTEIRO_ID, "item_id": 2})
    assert resp.status_code == 200, resp.text

    corpo = resp.json()
    assert set(corpo) == CAMPOS_FAVORITO
    assert corpo["usuario_id"] == FERRAMENTEIRO_ID
    assert corpo["item_id"] == 2
    assert corpo["favoritado"] is True
    assert ISO_UTC.fullmatch(corpo["criado_em"]), corpo["criado_em"]
    assert parse_iso(corpo["criado_em"]) >= antes - timedelta(seconds=1)
    assert corpo["item"]["id"] == 2
    assert corpo["item"]["codigo_kardex"] == "KDX-1021"
    assert corpo["item"]["locacao"]["endereco_formatado"] == "A1-G03-P06"

    favoritos = listar_favoritos(client_isolado, FERRAMENTEIRO_ID)
    assert favoritos[0]["item_id"] == 2
    assert {f["item_id"] for f in favoritos} == {1, 2, 5}


def test_favoritar_duas_vezes_e_idempotente(client_isolado):
    primeiro = client_isolado.post("/api/favoritos", json={"usuario_id": CONSULTA_ID, "item_id": 7}).json()
    segundo = client_isolado.post("/api/favoritos", json={"usuario_id": CONSULTA_ID, "item_id": 7}).json()

    assert primeiro["id"] == segundo["id"]
    assert segundo["favoritado"] is True
    ids = [f["item_id"] for f in listar_favoritos(client_isolado, CONSULTA_ID)]
    assert ids.count(7) == 1


def test_alternar_favorito_adiciona_e_remove(client_isolado):
    # Item 10 ainda não é favorito do Usuário de Consulta (id 2).
    adicionado = client_isolado.post(
        "/api/favoritos/alternar",
        json={"usuario_id": CONSULTA_ID, "item_id": 10},
    )
    assert adicionado.status_code == 200, adicionado.text
    assert adicionado.json()["favoritado"] is True
    assert 10 in {f["item_id"] for f in listar_favoritos(client_isolado, CONSULTA_ID)}

    removido = client_isolado.post(
        "/api/favoritos/alternar",
        json={"usuario_id": CONSULTA_ID, "item_id": 10},
    )
    assert removido.status_code == 200, removido.text
    corpo_rem = removido.json()
    assert corpo_rem["favoritado"] is False
    assert corpo_rem["id"] is None
    assert corpo_rem["criado_em"] is None
    assert corpo_rem["item"]["id"] == 10
    assert 10 not in {f["item_id"] for f in listar_favoritos(client_isolado, CONSULTA_ID)}


def test_delete_favorito_remove_e_e_idempotente(client_isolado):
    # Item 1 começa favoritado pelo usuário 1 no seed.
    resp = client_isolado.delete("/api/favoritos/1", params={"usuario_id": FERRAMENTEIRO_ID})
    assert resp.status_code == 200, resp.text
    assert resp.json()["favoritado"] is False
    assert 1 not in {f["item_id"] for f in listar_favoritos(client_isolado, FERRAMENTEIRO_ID)}

    # Segunda remoção do mesmo item mantém idempotência sem retornar 404.
    repetida = client_isolado.delete("/api/favoritos/1", params={"usuario_id": FERRAMENTEIRO_ID})
    assert repetida.status_code == 200, repetida.text
    assert repetida.json()["favoritado"] is False


def test_rotas_de_favoritos_sem_prefixo_api_funcionam(client_isolado):
    resp = client_isolado.post("/favoritos/alternar", json={"usuario_id": FERRAMENTEIRO_ID, "item_id": 11})
    assert resp.status_code == 200
    assert resp.json()["favoritado"] is True
    assert 11 in {f["item_id"] for f in listar_favoritos(client_isolado, FERRAMENTEIRO_ID, rota="/favoritos")}
    assert client_isolado.delete("/favoritos/11", params={"usuario_id": FERRAMENTEIRO_ID}).json()["favoritado"] is False


def test_favoritos_sao_isolados_por_usuario(client_isolado):
    antes_u2 = [f["item_id"] for f in listar_favoritos(client_isolado, CONSULTA_ID)]
    antes_u3 = [f["item_id"] for f in listar_favoritos(client_isolado, FERRAMENTEIRO_APOIO_ID)]

    assert client_isolado.post("/api/favoritos", json={"usuario_id": FERRAMENTEIRO_ID, "item_id": 12}).status_code == 200
    assert client_isolado.delete("/api/favoritos/5", params={"usuario_id": FERRAMENTEIRO_ID}).status_code == 200

    assert [f["item_id"] for f in listar_favoritos(client_isolado, CONSULTA_ID)] == antes_u2
    assert [f["item_id"] for f in listar_favoritos(client_isolado, FERRAMENTEIRO_APOIO_ID)] == antes_u3


def test_reabrir_ficha_a_partir_do_favorito_traz_estado_atualizado(client_isolado):
    # Cadastra item 19 (UC03), favorita (UC05), altera status (UC04) e abre a ficha pelo favorito.
    criado = client_isolado.post(
        "/api/itens",
        json={
            "usuario_id": FERRAMENTEIRO_ID,
            "codigo_kardex": "KDX-1050",
            "descricao": "Fresa de topo metal duro Ø 10mm",
            "tipo_item": "Ferramenta",
            "quantidade_padrao": 5,
            "status_disponibilidade": "Disponível",
            "locacao": {"armario": "A3", "gaveta": "G02", "posicao": "P01"},
        },
    )
    assert criado.status_code == 201, criado.text
    novo_id = criado.json()["item"]["id"]

    fav = client_isolado.post("/api/favoritos", json={"usuario_id": CONSULTA_ID, "item_id": novo_id})
    assert fav.status_code == 200
    assert fav.json()["item"]["id"] == novo_id

    client_isolado.patch(
        f"/api/itens/{novo_id}/disponibilidade",
        json={
            "usuario_id": FERRAMENTEIRO_ID,
            "status_disponibilidade": "Segregado",
            "motivo_segregacao": "Em inspeção dimensional",
        },
    )

    favorito_listado = listar_favoritos(client_isolado, CONSULTA_ID)[0]
    assert favorito_listado["item"]["status_disponibilidade"] == "Segregado"
    ficha = client_isolado.get(f"/itens/{favorito_listado['item_id']}/ficha").json()
    assert ficha["codigo_kardex"] == "KDX-1050"
    assert ficha["status_disponibilidade"] == "Segregado"
    assert ficha["motivo_segregacao"] == "Em inspeção dimensional"


# --------------------------------------------------------------------------- #
# Rastreabilidade de buscas (<<include>> UC01) e histórico recente (UC05)
# --------------------------------------------------------------------------- #

def test_busca_com_usuario_id_registra_historico_automaticamente(client_isolado):
    antes = agora_utc()
    resp_busca = client_isolado.get("/busca", params={"q": "  op202604  ", "usuario_id": FERRAMENTEIRO_ID})
    assert resp_busca.status_code == 200
    resultados = resp_busca.json()
    assert len(resultados) == 2

    historico = listar_historico(client_isolado, FERRAMENTEIRO_ID)
    mais_recente = historico[0]
    assert set(mais_recente) == CAMPOS_HISTORICO
    assert mais_recente["usuario_id"] == FERRAMENTEIRO_ID
    assert mais_recente["termo_busca"] == "op202604"
    assert isinstance(mais_recente["filtros"], dict)
    assert mais_recente["filtros"]["limit"] == 100
    assert mais_recente["filtros"]["offset"] == 0
    assert mais_recente["total_resultados"] == 2
    assert ISO_UTC.fullmatch(mais_recente["consultado_em"]), mais_recente["consultado_em"]
    assert parse_iso(mais_recente["consultado_em"]) >= antes - timedelta(seconds=1)


def test_busca_sem_resultado_tambem_registra_total_zero(client_isolado):
    resp = client_isolado.get("/busca", params={"q": "KDX-INEXISTENTE-999", "usuario_id": CONSULTA_ID})
    assert resp.status_code == 200
    assert resp.json() == []

    mais_recente = listar_historico(client_isolado, CONSULTA_ID)[0]
    assert mais_recente["termo_busca"] == "KDX-INEXISTENTE-999"
    assert mais_recente["total_resultados"] == 0


def test_busca_anonima_nao_suja_historico_dos_usuarios(client_isolado):
    hist_u1_antes = listar_historico(client_isolado, FERRAMENTEIRO_ID)
    hist_u2_antes = listar_historico(client_isolado, CONSULTA_ID)

    assert client_isolado.get("/busca", params={"q": "fresa"}).status_code == 200

    assert listar_historico(client_isolado, FERRAMENTEIRO_ID) == hist_u1_antes
    assert listar_historico(client_isolado, CONSULTA_ID) == hist_u2_antes


def test_busca_com_usuario_inexistente_nao_quebra_uc01(client_isolado):
    resp = client_isolado.get("/busca", params={"q": "kdx1020", "usuario_id": 999})
    assert resp.status_code == 200
    assert [i["id"] for i in resp.json()] == [1]


def test_historico_e_ordenado_do_mais_recente_ao_mais_antigo_e_isolado(client_isolado):
    client_isolado.get("/busca", params={"q": "VE-330", "usuario_id": CONSULTA_ID})
    client_isolado.get("/busca", params={"q": "Retífica 01", "usuario_id": CONSULTA_ID})
    client_isolado.get("/busca", params={"q": "4010", "usuario_id": FERRAMENTEIRO_APOIO_ID})

    hist_u2 = listar_historico(client_isolado, CONSULTA_ID)
    assert [h["termo_busca"] for h in hist_u2[:2]] == ["Retífica 01", "VE-330"]
    assert all(h["usuario_id"] == CONSULTA_ID for h in hist_u2)

    hist_u3 = listar_historico(client_isolado, FERRAMENTEIRO_APOIO_ID)
    assert hist_u3[0]["termo_busca"] == "4010"
    assert "Retífica 01" not in [h["termo_busca"] for h in hist_u3]


def test_historico_respeita_limite_padrao_e_customizado(client_isolado):
    for n in range(12):
        assert client_isolado.get("/busca", params={"q": f"termo-{n}", "usuario_id": FERRAMENTEIRO_APOIO_ID}).status_code == 200

    padrao = listar_historico(client_isolado, FERRAMENTEIRO_APOIO_ID)
    assert len(padrao) == 10
    assert padrao[0]["termo_busca"] == "termo-11"

    completo = listar_historico(client_isolado, FERRAMENTEIRO_APOIO_ID, limite=15)
    assert len(completo) == 13  # 12 novos + 1 do seed


def test_reabrir_busca_pelo_historico_retorna_mesmo_total_e_atualiza_topo(client_isolado):
    entrada = listar_historico(client_isolado, FERRAMENTEIRO_ID)[-1]  # mais antiga do seed: Usinagem 01
    resp = client_isolado.get("/busca", params={"q": entrada["termo_busca"], "usuario_id": FERRAMENTEIRO_ID})
    assert resp.status_code == 200
    assert len(resp.json()) == entrada["total_resultados"]

    topo = listar_historico(client_isolado, FERRAMENTEIRO_ID)[0]
    assert topo["termo_busca"] == entrada["termo_busca"]
    assert topo["total_resultados"] == len(resp.json())


def test_rota_historico_sem_prefixo_api_funciona(client_isolado):
    hist = listar_historico(client_isolado, FERRAMENTEIRO_ID, rota="/historico-buscas")
    assert len(hist) == 3


# --------------------------------------------------------------------------- #
# Erros, recursos inexistentes e validações (UC05)
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "metodo,rota,params,body",
    [
        ("GET", "/api/favoritos", {"usuario_id": 999}, None),
        ("POST", "/api/favoritos", None, {"usuario_id": 999, "item_id": 1}),
        ("POST", "/api/favoritos", None, {"usuario_id": 1, "item_id": 9999}),
        ("POST", "/api/favoritos/alternar", None, {"usuario_id": 999, "item_id": 1}),
        ("POST", "/api/favoritos/alternar", None, {"usuario_id": 1, "item_id": 9999}),
        ("DELETE", "/api/favoritos/1", {"usuario_id": 999}, None),
        ("DELETE", "/api/favoritos/9999", {"usuario_id": 1}, None),
        ("GET", "/api/historico-buscas", {"usuario_id": 999}, None),
    ],
)
def test_usuario_ou_item_inexistente_retorna_404(client_isolado, metodo, rota, params, body):
    resp = client_isolado.request(metodo, rota, params=params, json=body)
    assert resp.status_code == 404, resp.text


@pytest.mark.parametrize(
    "metodo,rota,params,body",
    [
        ("GET", "/api/favoritos", {}, None),
        ("GET", "/api/favoritos", {"usuario_id": 0}, None),
        ("POST", "/api/favoritos", None, {"usuario_id": 0, "item_id": 1}),
        ("POST", "/api/favoritos", None, {"usuario_id": 1, "item_id": -5}),
        ("POST", "/api/favoritos", None, {"usuario_id": True, "item_id": 1}),
        ("POST", "/api/favoritos/alternar", None, {"usuario_id": 1, "item_id": False}),
        ("POST", "/api/favoritos/alternar", None, {"usuario_id": "abc", "item_id": 1}),
        ("DELETE", "/api/favoritos/0", {"usuario_id": 1}, None),
        ("DELETE", "/api/favoritos/1", {"usuario_id": -1}, None),
        ("GET", "/api/historico-buscas", {"usuario_id": 0}, None),
        ("GET", "/api/historico-buscas", {"usuario_id": 1, "limite": 0}, None),
        ("GET", "/api/historico-buscas", {"usuario_id": 1, "limite": 51}, None),
        ("GET", "/api/historico-buscas", {"usuario_id": 1, "limite": "dez"}, None),
    ],
)
def test_parametros_invalidos_sao_rejeitados(client_isolado, metodo, rota, params, body):
    resp = client_isolado.request(metodo, rota, params=params, json=body)
    assert resp.status_code in (400, 422), f"{resp.status_code}: {resp.text}"


# --------------------------------------------------------------------------- #
# Base fictícia do Incremento 5 (seed)
# --------------------------------------------------------------------------- #

def test_seed_possui_favoritos_e_historico_iniciais_por_usuario(client, base_ficticia):
    assert len(base_ficticia["favoritos"]) >= 4
    assert len(base_ficticia["historico_buscas"]) >= 4

    fav_u1 = listar_favoritos(client, FERRAMENTEIRO_ID)
    assert [f["item_id"] for f in fav_u1] == [5, 1]  # ordenado do mais recente ao mais antigo

    fav_u2 = listar_favoritos(client, CONSULTA_ID)
    assert [f["item_id"] for f in fav_u2] == [16, 3]

    hist_u1 = listar_historico(client, FERRAMENTEIRO_ID)
    assert [h["termo_busca"] for h in hist_u1] == ["KDX-1020", "OP-2026-04", "Usinagem 01"]
    assert hist_u1[0]["filtros"] == {"status_disponibilidade": "Disponível"}


def test_seed_rejeita_favorito_duplicado_ou_inexistente(base_ficticia):
    favs = copy.deepcopy(base_ficticia["favoritos"])
    favs[1]["item_id"] = favs[0]["item_id"]
    favs[1]["usuario_id"] = favs[0]["usuario_id"]
    with pytest.raises(ValueError):
        seed.validar_favoritos(favs, base_ficticia["itens"], base_ficticia["usuarios"])

    favs_bad = copy.deepcopy(base_ficticia["favoritos"])
    favs_bad[0]["item_id"] = 9999
    with pytest.raises(ValueError):
        seed.validar_favoritos(favs_bad, base_ficticia["itens"], base_ficticia["usuarios"])


def test_seed_rejeita_historico_com_termo_vazio_ou_contagem_negativa(base_ficticia):
    hist = copy.deepcopy(base_ficticia["historico_buscas"])
    hist[0]["termo_busca"] = "   "
    with pytest.raises(ValueError):
        seed.validar_historico_buscas(hist, base_ficticia["usuarios"])

    hist2 = copy.deepcopy(base_ficticia["historico_buscas"])
    hist2[0]["total_resultados"] = -1
    with pytest.raises(ValueError):
        seed.validar_historico_buscas(hist2, base_ficticia["usuarios"])
