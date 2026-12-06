"""Testes do Incremento 3: cadastro de nova ferramenta/insumo (UC03 — POST /api/itens).

Contrato combinado pelo grupo (resumo):
- Request: usuario_id, identificadores (codigo_kardex, numero, codigo_ve, medida_oring),
  descricao, tipo_item, quantidade_padrao, status_disponibilidade, op, estacao,
  locacao {armario, gaveta, posicao}, ficha_tecnica {especificacoes_medidas,
  url_imagem_ilustrativa, observacoes_preparacao} e divergencia {registrar, observacao}.
- Response 201: {"item": {..., "locacao": {..., "endereco_formatado"}, "ficha_tecnica": {...},
  "ultima_atualizacao"}, "divergencia_registrada": {...} | null}

Cobertura pedida:
- Criação com sucesso (201) e contrato JSON.
- Busca imediata pelos 8 campos após cadastrar (com e sem ponto/traço/maiúsculas).
- Ficha técnica e histórico de divergências vinculados ao item novo.
- Extensão: registro de divergência/inconsistência no cadastro.
- Bloqueio por perfil sem permissão (403).
- codigo_kardex duplicado (inclusive escrito de outro jeito).
- Dados inválidos (nada é gravado quando o cadastro falha).
"""

import copy
import re
from datetime import datetime, timedelta, timezone

import pytest

FERRAMENTEIRO_ID = 1
CONSULTA_ID = 2

ISO_UTC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")

CAMPOS_ITEM_CADASTRO = {
    "id",
    "codigo_kardex",
    "numero",
    "codigo_ve",
    "medida_oring",
    "descricao",
    "tipo_item",
    "quantidade_padrao",
    "status_disponibilidade",
    "op",
    "estacao",
    "locacao",
    "ficha_tecnica",
    "ultima_atualizacao",
}
CAMPOS_FICHA = {"especificacoes_medidas", "url_imagem_ilustrativa", "observacoes_preparacao"}
CAMPOS_DIVERGENCIA = {
    "id",
    "ferramenta_id",
    "usuario_id",
    "usuario_nome",
    "valor_anterior",
    "valor_novo",
    "data_resolucao",
}

# Exemplo exato do contrato (OP-2026-04 já existe no seed; Fresagem 01 está no catálogo de estações).
ITEM_CONTRATO = {
    "usuario_id": FERRAMENTEIRO_ID,
    "codigo_kardex": "KDX-1050",
    "numero": "1050",
    "codigo_ve": "VE-90",
    "medida_oring": "14x2.5mm",
    "descricao": "Fresa de topo metal duro Ø 10mm",
    "tipo_item": "Ferramenta",
    "quantidade_padrao": 5,
    "status_disponibilidade": "Disponível",
    "op": "OP-2026-04",
    "estacao": "Fresagem 01",
    "locacao": {"armario": "A3", "gaveta": "G02", "posicao": "P01"},
    "ficha_tecnica": {
        "especificacoes_medidas": "Diâmetro 10mm, haste 10mm, 4 cortes",
        "url_imagem_ilustrativa": "/img/item19.png",
        "observacoes_preparacao": "Conferir batimento radial antes da montagem",
    },
    "divergencia": {"registrar": False, "observacao": ""},
}


def novo_item(**alteracoes) -> dict:
    """Cópia do item do contrato com alterações (use ``locacao=...``, ``divergencia=...`` etc.)."""
    body = copy.deepcopy(ITEM_CONTRATO)
    body.update(alteracoes)
    return body


def cadastrar(client, body: dict):
    return client.post("/api/itens", json=body)


def total_itens(client) -> int:
    return len(client.get("/itens", params={"limit": 500}).json())


def agora_utc() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def parse_iso(valor: str) -> datetime:
    return datetime.fromisoformat(valor.replace("Z", "+00:00"))


@pytest.fixture
def cadastrado(client_isolado):
    """Cadastra o item do contrato e devolve (client, corpo da resposta)."""
    resp = cadastrar(client_isolado, novo_item())
    assert resp.status_code == 201, resp.text
    return client_isolado, resp.json()


# --------------------------------------------------------------------------- #
# Criação com sucesso (201)
# --------------------------------------------------------------------------- #

def test_cadastro_retorna_201_com_item_completo(client_isolado, itens_ficticios):
    antes = agora_utc()
    resp = cadastrar(client_isolado, novo_item())
    assert resp.status_code == 201, resp.text

    corpo = resp.json()
    assert set(corpo) == {"item", "divergencia_registrada"}
    item = corpo["item"]
    assert CAMPOS_ITEM_CADASTRO <= set(item)

    assert item["id"] == len(itens_ficticios) + 1  # 19: próximo id depois do seed
    assert item["codigo_kardex"] == "KDX-1050"
    assert item["numero"] == "1050"
    assert item["codigo_ve"] == "VE-90"
    assert item["medida_oring"] == "14x2.5mm"
    assert item["descricao"] == "Fresa de topo metal duro Ø 10mm"
    assert item["tipo_item"] == "Ferramenta"
    assert item["quantidade_padrao"] == 5
    assert item["status_disponibilidade"] == "Disponível"
    assert item["op"] == "OP-2026-04"
    assert item["estacao"] == "Fresagem 01"
    assert item["locacao"] == {
        "armario": "A3",
        "gaveta": "G02",
        "posicao": "P01",
        "endereco_formatado": "A3-G02-P01",
    }
    assert {k: item["ficha_tecnica"][k] for k in CAMPOS_FICHA} == ITEM_CONTRATO["ficha_tecnica"]
    assert ISO_UTC.fullmatch(item["ultima_atualizacao"]), item["ultima_atualizacao"]
    assert parse_iso(item["ultima_atualizacao"]) >= antes - timedelta(seconds=1)


def test_sem_divergencia_retorna_null(client_isolado):
    corpo = cadastrar(client_isolado, novo_item()).json()
    assert corpo["divergencia_registrada"] is None


def test_bloco_divergencia_ausente_tambem_retorna_null(client_isolado):
    body = novo_item()
    del body["divergencia"]
    resp = cadastrar(client_isolado, body)
    assert resp.status_code == 201, resp.text
    assert resp.json()["divergencia_registrada"] is None


def test_item_aparece_na_listagem(client_isolado, itens_ficticios):
    assert total_itens(client_isolado) == len(itens_ficticios)
    novo_id = cadastrar(client_isolado, novo_item()).json()["item"]["id"]
    assert total_itens(client_isolado) == len(itens_ficticios) + 1
    assert novo_id in {i["id"] for i in client_isolado.get("/itens", params={"limit": 500}).json()}


def test_insumo_em_kit_sem_campos_opcionais(client_isolado):
    body = {
        "usuario_id": FERRAMENTEIRO_ID,
        "codigo_kardex": "KDX-9001",
        "descricao": "Arruela de vedação de cobre 1/2 pol",
        "tipo_item": "Insumo",
        "quantidade_padrao": 20,
        "status_disponibilidade": "Disponível",
        "locacao": {"armario": "A3", "gaveta": "G06", "posicao": "P09"},
    }
    resp = cadastrar(client_isolado, body)
    assert resp.status_code == 201, resp.text
    item = resp.json()["item"]
    assert item["tipo_item"] == "Insumo"
    assert item["quantidade_padrao"] == 20
    assert item["op"] is None and item["numero"] is None and item["medida_oring"] is None


@pytest.mark.parametrize("status", ["Disponível", "Indisponível", "Segregado"])
def test_aceita_os_tres_status(client_isolado, status):
    resp = cadastrar(client_isolado, novo_item(status_disponibilidade=status))
    assert resp.status_code == 201, resp.text
    assert resp.json()["item"]["status_disponibilidade"] == status


# --------------------------------------------------------------------------- #
# Normalização e vínculos com OP / Estação
# --------------------------------------------------------------------------- #

def test_normaliza_espacos_caixa_e_separadores(client_isolado):
    body = novo_item(
        codigo_kardex="  kdx - 1051 ",
        codigo_ve=" ve-91 ",
        descricao="  Fresa   de topo   metal duro  ",
        locacao={"armario": " a3 ", "gaveta": "g02", "posicao": " p02"},
    )
    resp = cadastrar(client_isolado, body)
    assert resp.status_code == 201, resp.text
    item = resp.json()["item"]
    assert item["codigo_kardex"] == "KDX-1051"
    assert item["codigo_ve"] == "VE-91"
    assert item["descricao"] == "Fresa de topo metal duro"
    assert item["locacao"]["endereco_formatado"] == "A3-G02-P02"


def test_reaproveita_op_e_estacao_existentes(client_isolado):
    ops_antes = client_isolado.get("/api/ops").json()
    estacoes_antes = client_isolado.get("/api/estacoes").json()

    item = cadastrar(client_isolado, novo_item(op="op 2026 04", estacao="usinagem 02")).json()["item"]

    assert item["op"] == "OP-2026-04"
    assert item["estacao"] == "Usinagem 02"
    assert client_isolado.get("/api/ops").json() == ops_antes
    assert client_isolado.get("/api/estacoes").json() == estacoes_antes


def test_cria_op_e_estacao_novas_quando_nao_existem(client_isolado):
    item = cadastrar(client_isolado, novo_item(op="OP-2026-09", estacao="Montagem 05")).json()["item"]
    assert item["op"] == "OP-2026-09"
    assert item["estacao"] == "Montagem 05"
    assert "OP-2026-09" in {o["codigo_op"] for o in client_isolado.get("/api/ops").json()}
    assert "Montagem 05" in {e["nome"] for e in client_isolado.get("/api/estacoes").json()}


def test_catalogo_de_apoio_traz_ops_e_estacoes_do_seed(client_isolado, base_ficticia):
    ops = {o["codigo_op"] for o in client_isolado.get("/api/ops").json()}
    estacoes = {e["nome"] for e in client_isolado.get("/api/estacoes").json()}
    assert {o["codigo_op"] for o in base_ficticia["ops"]} <= ops
    assert {e["nome"] for e in base_ficticia["estacoes"]} <= estacoes
    assert "OP-2026-07" in ops  # OP do catálogo sem itens ainda
    assert "Fresagem 01" in estacoes


def test_locacao_compartilhada_nao_altera_item_existente(client_isolado):
    # Cadastra na mesma posição do item 1 (A1-G03-P05) e depois move o item 1.
    cadastrar(client_isolado, novo_item(locacao={"armario": "A1", "gaveta": "G03", "posicao": "P05"}))
    client_isolado.patch(
        "/api/itens/1/locacao",
        json={"usuario_id": FERRAMENTEIRO_ID, "locacao": {"armario": "A9", "gaveta": "G09", "posicao": "P09"}},
    )
    loc = client_isolado.get("/itens/19/ficha").json()["locacao"]
    assert loc["endereco_formatado"] == "A1-G03-P05"


# --------------------------------------------------------------------------- #
# Busca imediata pelos 8 campos após cadastrar
# --------------------------------------------------------------------------- #

# (campo, termo como foi cadastrado, termo sem ponto/traço/maiúsculas)
BUSCA_8_CAMPOS = [
    ("op", "OP-2026-04", "op202604"),
    ("estacao", "Fresagem 01", "FRESAGEM01"),
    ("locacao", "A3-G02-P01", "a3g02p01"),
    ("kardex", "KDX-1050", "kdx1050"),
    ("numero", "1050", "1050"),
    ("ve", "VE-90", "ve90"),
    ("oring", "14x2.5mm", "14X25"),
    ("descricao", "Fresa de topo metal duro", "fresadetopometalduro"),
]


@pytest.mark.parametrize("campo,termo,termo_sem_pontuacao", BUSCA_8_CAMPOS, ids=[c[0] for c in BUSCA_8_CAMPOS])
def test_busca_imediata_pelos_8_campos(cadastrado, campo, termo, termo_sem_pontuacao):
    client, corpo = cadastrado
    novo_id = corpo["item"]["id"]
    for q in (termo, termo_sem_pontuacao):
        resultados = client.get("/busca", params={"q": q}).json()
        assert novo_id in {r["id"] for r in resultados}, f"{campo}: '{q}' não encontrou o item novo"


def test_busca_pelo_kardex_retorna_so_o_item_novo(cadastrado):
    client, corpo = cadastrado
    assert [r["id"] for r in client.get("/busca", params={"q": "kdx1050"}).json()] == [corpo["item"]["id"]]


# --------------------------------------------------------------------------- #
# Ficha técnica e histórico vinculados
# --------------------------------------------------------------------------- #

def test_ficha_tecnica_do_item_novo(cadastrado):
    client, corpo = cadastrado
    novo_id = corpo["item"]["id"]
    resp = client.get(f"/itens/{novo_id}/ficha")
    assert resp.status_code == 200
    ficha = resp.json()

    assert ficha["locacao"]["endereco_formatado"] == "A3-G02-P01"
    assert ficha["quantidade_padrao"] == 5
    assert ficha["tipo_item"] == "Ferramenta"
    assert {k: ficha["ficha_tecnica"][k] for k in CAMPOS_FICHA} == ITEM_CONTRATO["ficha_tecnica"]
    assert ficha["imagem_url"] == "/img/item19.png"  # a tela atual usa imagem_url
    assert ficha["ultima_atualizacao"] == corpo["item"]["ultima_atualizacao"]


def test_ficha_tambem_disponivel_em_api_itens(cadastrado):
    client, corpo = cadastrado
    novo_id = corpo["item"]["id"]
    assert client.get(f"/api/itens/{novo_id}").json()["codigo_kardex"] == "KDX-1050"


def test_historico_vazio_quando_nao_registra_divergencia(cadastrado):
    client, corpo = cadastrado
    resp = client.get(f"/api/itens/{corpo['item']['id']}/divergencias")
    assert resp.status_code == 200
    assert resp.json() == []


def test_item_novo_pode_ter_locacao_atualizada_depois(cadastrado):
    """O item cadastrado (UC03) entra no fluxo normal de atualização de locação (UC02)."""
    client, corpo = cadastrado
    novo_id = corpo["item"]["id"]
    resp = client.patch(
        f"/api/itens/{novo_id}/locacao",
        json={
            "usuario_id": FERRAMENTEIRO_ID,
            "locacao": {"armario": "A3", "gaveta": "G02", "posicao": "P03"},
            "registrar_divergencia": True,
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["divergencia_registrada"]["valor_anterior"] == "A3-G02-P01"


# --------------------------------------------------------------------------- #
# Extensão: divergência / inconsistência na conferência do cadastro
# --------------------------------------------------------------------------- #

@pytest.fixture
def cadastrado_com_divergencia(client_isolado):
    body = novo_item(divergencia={"registrar": True, "observacao": "Etiqueta física diferente do sistema"})
    resp = cadastrar(client_isolado, body)
    assert resp.status_code == 201, resp.text
    return client_isolado, resp.json()


def test_divergencia_registrada_no_cadastro(cadastrado_com_divergencia):
    _, corpo = cadastrado_com_divergencia
    div = corpo["divergencia_registrada"]
    item = corpo["item"]

    assert set(div) == CAMPOS_DIVERGENCIA
    assert div["ferramenta_id"] == item["id"]
    assert div["usuario_id"] == FERRAMENTEIRO_ID
    assert div["usuario_nome"] == "Ferramenteiro Teste"
    # Contrato: valor_novo traz o endereço formatado (podendo ter um complemento em texto).
    assert div["valor_novo"].startswith("A3-G02-P01")
    # Item novo não tinha endereço anterior: não pode vir um endereço Armário-Gaveta-Posição.
    assert div["valor_anterior"] is None or not re.fullmatch(r"\w+-\w+-\w+", div["valor_anterior"])
    assert ISO_UTC.fullmatch(div["data_resolucao"]), div["data_resolucao"]
    assert div["data_resolucao"] == item["ultima_atualizacao"]


def test_divergencia_do_cadastro_aparece_no_historico(cadastrado_com_divergencia):
    client, corpo = cadastrado_com_divergencia
    historico = client.get(f"/api/itens/{corpo['item']['id']}/divergencias").json()
    assert historico == [corpo["divergencia_registrada"]]


def test_divergencia_nao_afeta_historico_de_outros_itens(cadastrado_com_divergencia):
    client, _ = cadastrado_com_divergencia
    assert len(client.get("/api/itens/13/divergencias").json()) == 2  # só as do seed


# --------------------------------------------------------------------------- #
# Bloqueio por perfil sem permissão
# --------------------------------------------------------------------------- #

def test_usuario_de_consulta_recebe_403_e_nada_e_criado(client_isolado, itens_ficticios):
    resp = cadastrar(client_isolado, novo_item(usuario_id=CONSULTA_ID, divergencia={"registrar": True}))
    assert resp.status_code == 403, resp.text
    assert total_itens(client_isolado) == len(itens_ficticios)
    assert client_isolado.get("/busca", params={"q": "kdx1050"}).json() == []


def test_usuario_inexistente_e_bloqueado(client_isolado, itens_ficticios):
    resp = cadastrar(client_isolado, novo_item(usuario_id=999))
    assert resp.status_code in (403, 404), resp.text
    assert total_itens(client_isolado) == len(itens_ficticios)


def test_sem_usuario_id_e_rejeitado(client_isolado, itens_ficticios):
    body = novo_item()
    del body["usuario_id"]
    assert cadastrar(client_isolado, body).status_code == 422
    assert total_itens(client_isolado) == len(itens_ficticios)


# --------------------------------------------------------------------------- #
# codigo_kardex duplicado
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("kardex", ["KDX-1020", "kdx-1020", "KDX1020", " kdx 1020 "])
def test_kardex_ja_existente_no_seed_e_bloqueado(client_isolado, itens_ficticios, kardex):
    resp = cadastrar(client_isolado, novo_item(codigo_kardex=kardex))
    assert resp.status_code == 409, resp.text
    assert total_itens(client_isolado) == len(itens_ficticios)


def test_cadastrar_o_mesmo_item_duas_vezes(client_isolado, itens_ficticios):
    assert cadastrar(client_isolado, novo_item()).status_code == 201
    segunda = cadastrar(client_isolado, novo_item(divergencia={"registrar": True}))
    assert segunda.status_code == 409, segunda.text
    assert total_itens(client_isolado) == len(itens_ficticios) + 1
    # A tentativa duplicada não pode deixar divergência órfã.
    assert client_isolado.get("/api/itens/19/divergencias").json() == []


# --------------------------------------------------------------------------- #
# Dados inválidos (nada pode ser gravado)
# --------------------------------------------------------------------------- #

def _sem(campo: str) -> dict:
    body = novo_item()
    del body[campo]
    return body


CASOS_INVALIDOS = {
    "kardex_ausente": _sem("codigo_kardex"),
    "kardex_vazio": novo_item(codigo_kardex="   "),
    "kardex_so_tracos": novo_item(codigo_kardex="---"),
    "descricao_ausente": _sem("descricao"),
    "descricao_vazia": novo_item(descricao=""),
    "locacao_ausente": _sem("locacao"),
    "armario_vazio": novo_item(locacao={"armario": "", "gaveta": "G02", "posicao": "P01"}),
    "posicao_ausente": novo_item(locacao={"armario": "A3", "gaveta": "G02"}),
    "gaveta_so_tracos": novo_item(locacao={"armario": "A3", "gaveta": "--", "posicao": "P01"}),
    "quantidade_zero": novo_item(quantidade_padrao=0),
    "quantidade_negativa": novo_item(quantidade_padrao=-5),
    "quantidade_texto": novo_item(quantidade_padrao="cinco"),
    "quantidade_booleana": novo_item(quantidade_padrao=True),
    "tipo_item_invalido": novo_item(tipo_item="Máquina"),
    "status_invalido": novo_item(status_disponibilidade="Perdido"),
    "op_so_pontuacao": novo_item(op="--"),
    "registrar_invalido": novo_item(divergencia={"registrar": "talvez"}),
    "usuario_id_texto": novo_item(usuario_id="abc"),
}


@pytest.mark.parametrize("body", CASOS_INVALIDOS.values(), ids=CASOS_INVALIDOS.keys())
def test_dados_invalidos_sao_rejeitados_sem_gravar(client_isolado, itens_ficticios, body):
    ops_antes = client_isolado.get("/api/ops").json()
    resp = cadastrar(client_isolado, body)

    assert resp.status_code in (400, 422), f"{resp.status_code}: {resp.text}"
    assert total_itens(client_isolado) == len(itens_ficticios)
    assert client_isolado.get("/api/ops").json() == ops_antes  # rollback não deixa OP/estação órfã


def test_erro_de_validacao_explica_o_campo(client_isolado):
    resp = cadastrar(client_isolado, novo_item(descricao="  "))
    assert resp.status_code == 400
    assert "descricao" in resp.json()["detail"]


def test_falha_nao_deixa_estacao_nova_orfa(client_isolado):
    # Kardex duplicado + estação nova: a estação não pode ficar gravada.
    resp = cadastrar(client_isolado, novo_item(codigo_kardex="KDX-1020", estacao="Estação Fantasma 99"))
    assert resp.status_code == 409
    assert "Estação Fantasma 99" not in {e["nome"] for e in client_isolado.get("/api/estacoes").json()}


# --------------------------------------------------------------------------- #
# Base fictícia do Incremento 3 (seed)
# --------------------------------------------------------------------------- #

def test_seed_status_alinhados_ao_cadastro(base_ficticia):
    assert {i["status_disponibilidade"] for i in base_ficticia["itens"]} <= {
        "Disponível",
        "Indisponível",
        "Segregado",
    }


def test_seed_todos_os_itens_tem_tipo_e_especificacoes(base_ficticia):
    for item in base_ficticia["itens"]:
        assert item["tipo_item"] in {"Ferramenta", "Insumo"}, item["id"]
        assert item["especificacoes_medidas"], item["id"]


def test_seed_catalogo_cobre_ops_e_estacoes_dos_itens(base_ficticia):
    ops = {o["codigo_op"] for o in base_ficticia["ops"]}
    estacoes = {e["nome"] for e in base_ficticia["estacoes"]}
    assert {i["op"] for i in base_ficticia["itens"] if i["op"]} <= ops
    assert {i["estacao"] for i in base_ficticia["itens"]} <= estacoes


def test_seed_rejeita_status_fora_do_padrao(base_ficticia):
    import seed

    itens = copy.deepcopy(base_ficticia["itens"])
    itens[0]["status_disponibilidade"] = "Em reposição"
    with pytest.raises(ValueError):
        seed.validar_itens(itens)


def test_ficha_do_seed_traz_tipo_e_especificacoes(client):
    ficha = client.get("/itens/1/ficha").json()
    assert ficha["tipo_item"] == "Insumo"
    assert ficha["ficha_tecnica"]["especificacoes_medidas"].startswith("Inserto CNMG 120408")
