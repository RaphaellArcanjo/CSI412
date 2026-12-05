"""Testes do Incremento 2: atualização de locação (UC02) e registro de divergências.

Contrato combinado pelo grupo:
- PATCH /api/itens/{id}/locacao  body {"usuario_id", "locacao": {armario, gaveta, posicao}, "registrar_divergencia"}
  -> {"item": {..., "locacao": {..., "endereco_formatado"}, "ultima_atualizacao"},
      "divergencia_registrada": {...} | null}
- GET   /api/itens/{id}/divergencias -> lista do mais recente para o mais antigo.

Cobertura:
- UC02 fluxo principal: Ferramenteiro atualiza a locação, ``ultima_atualizacao`` muda.
- Extensão: registrar divergência física (valor anterior/novo, usuário, data).
- Bloqueio por perfil sem permissão (Usuário de Consulta / usuário inexistente).
- Dados inválidos (campos vazios, ausentes ou com tipo errado) não alteram nada.
- Item inexistente.
- Base fictícia do Incremento 2 (usuários, ultima_atualizacao, divergências iniciais).
"""

import copy
import re
from datetime import datetime, timedelta, timezone

import pytest
import seed

FERRAMENTEIRO_ID = 1  # "Ferramenteiro Teste" (mesmo id usado no seletor de perfil do front)
CONSULTA_ID = 2  # "Usuário de Consulta Teste"
FERRAMENTEIRO_APOIO_ID = 3

ISO_UTC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")

CAMPOS_ITEM = {
    "id",
    "codigo_kardex",
    "numero",
    "codigo_ve",
    "medida_oring",
    "descricao",
    "op",
    "estacao",
    "locacao",
    "quantidade_padrao",
    "status_disponibilidade",
    "imagem_url",
    "ultima_atualizacao",
}
CAMPOS_DIVERGENCIA = {
    "id",
    "ferramenta_id",
    "usuario_id",
    "usuario_nome",
    "valor_anterior",
    "valor_novo",
    "data_resolucao",
}


def payload(armario="A2", gaveta="G01", posicao="P04", usuario_id=FERRAMENTEIRO_ID, registrar=False) -> dict:
    return {
        "usuario_id": usuario_id,
        "locacao": {"armario": armario, "gaveta": gaveta, "posicao": posicao},
        "registrar_divergencia": registrar,
    }


def patch_locacao(client, item_id: int, body: dict):
    return client.patch(f"/api/itens/{item_id}/locacao", json=body)


def divergencias(client, item_id: int) -> list[dict]:
    resp = client.get(f"/api/itens/{item_id}/divergencias")
    assert resp.status_code == 200, resp.text
    return resp.json()


def endereco_atual(client, item_id: int) -> str:
    loc = client.get(f"/itens/{item_id}/ficha").json()["locacao"]
    return f"{loc['armario']}-{loc['gaveta']}-{loc['posicao']}"


def parse_iso(valor: str) -> datetime:
    return datetime.fromisoformat(valor.replace("Z", "+00:00"))


def agora_utc() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


# --------------------------------------------------------------------------- #
# UC02 — fluxo principal (sem divergência)
# --------------------------------------------------------------------------- #

def test_ferramenteiro_atualiza_locacao(client_isolado):
    antes = agora_utc()
    resp = patch_locacao(client_isolado, 1, payload())
    assert resp.status_code == 200, resp.text

    item = resp.json()["item"]
    assert item["id"] == 1
    assert item["locacao"] == {
        "armario": "A2",
        "gaveta": "G01",
        "posicao": "P04",
        "endereco_formatado": "A2-G01-P04",
    }
    assert ISO_UTC.fullmatch(item["ultima_atualizacao"]), item["ultima_atualizacao"]
    assert parse_iso(item["ultima_atualizacao"]) >= antes - timedelta(seconds=1)


def test_sem_registrar_divergencia_retorna_null_e_nao_grava_historico(client_isolado):
    qtd_antes = len(divergencias(client_isolado, 1))
    resp = patch_locacao(client_isolado, 1, payload(registrar=False))
    assert resp.status_code == 200, resp.text
    assert resp.json()["divergencia_registrada"] is None
    assert len(divergencias(client_isolado, 1)) == qtd_antes


def test_nova_locacao_persiste_na_ficha_e_na_busca(client_isolado):
    assert patch_locacao(client_isolado, 1, payload()).status_code == 200

    ficha = client_isolado.get("/itens/1/ficha").json()
    assert {k: ficha["locacao"][k] for k in ("armario", "gaveta", "posicao")} == {
        "armario": "A2",
        "gaveta": "G01",
        "posicao": "P04",
    }
    assert ISO_UTC.fullmatch(ficha["ultima_atualizacao"] or ""), ficha["ultima_atualizacao"]

    assert 1 in {i["id"] for i in client_isolado.get("/busca", params={"q": "a2g01p04"}).json()}
    assert 1 not in {i["id"] for i in client_isolado.get("/busca", params={"q": "a1g03p05"}).json()}


def test_ultima_atualizacao_muda_apos_atualizar(client_isolado):
    anterior = client_isolado.get("/itens/2/ficha").json()["ultima_atualizacao"]
    nova = patch_locacao(client_isolado, 2, payload("A9", "G09", "P09")).json()["item"]["ultima_atualizacao"]
    assert nova != anterior
    assert parse_iso(nova) > parse_iso(anterior)


def test_espacos_extras_sao_removidos(client_isolado):
    resp = patch_locacao(client_isolado, 1, payload("  A2 ", " G01", "P04  "))
    assert resp.status_code == 200, resp.text
    assert resp.json()["item"]["locacao"]["endereco_formatado"] == "A2-G01-P04"


def test_mover_item_nao_altera_outro_item_na_mesma_locacao(client_isolado):
    # Item 2 passa a dividir a locação A1-G03-P05 com o item 1...
    assert patch_locacao(client_isolado, 2, payload("A1", "G03", "P05")).status_code == 200
    # ...e mover o item 1 depois não pode arrastar o item 2 junto.
    assert patch_locacao(client_isolado, 1, payload("A9", "G09", "P09")).status_code == 200
    assert endereco_atual(client_isolado, 1) == "A9-G09-P09"
    assert endereco_atual(client_isolado, 2) == "A1-G03-P05"


def test_resposta_segue_contrato_json(client_isolado):
    corpo = patch_locacao(client_isolado, 1, payload(registrar=True)).json()
    assert set(corpo) == {"item", "divergencia_registrada"}
    assert CAMPOS_ITEM <= set(corpo["item"])
    assert set(corpo["item"]["locacao"]) == {"armario", "gaveta", "posicao", "endereco_formatado"}
    assert set(corpo["divergencia_registrada"]) == CAMPOS_DIVERGENCIA


# --------------------------------------------------------------------------- #
# Extensão — registro de divergência física
# --------------------------------------------------------------------------- #

def test_registra_divergencia_com_valor_anterior_e_novo(client_isolado):
    resp = patch_locacao(client_isolado, 1, payload(registrar=True))
    assert resp.status_code == 200, resp.text
    corpo = resp.json()
    div = corpo["divergencia_registrada"]

    assert div["ferramenta_id"] == 1
    assert div["usuario_id"] == FERRAMENTEIRO_ID
    assert div["usuario_nome"] == "Ferramenteiro Teste"
    assert div["valor_anterior"] == "A1-G03-P05"
    assert div["valor_novo"] == "A2-G01-P04"
    assert ISO_UTC.fullmatch(div["data_resolucao"]), div["data_resolucao"]
    assert div["data_resolucao"] == corpo["item"]["ultima_atualizacao"]


def test_divergencia_aparece_primeiro_no_historico(client_isolado):
    qtd_antes = len(divergencias(client_isolado, 1))
    div = patch_locacao(client_isolado, 1, payload(registrar=True)).json()["divergencia_registrada"]

    historico = divergencias(client_isolado, 1)
    assert len(historico) == qtd_antes + 1
    assert historico[0] == div


def test_duas_divergencias_seguidas_encadeiam_valores(client_isolado):
    patch_locacao(client_isolado, 5, payload("A2", "G02", "P07", registrar=True))
    segunda = patch_locacao(
        client_isolado, 5, payload("A2", "G02", "P08", usuario_id=FERRAMENTEIRO_APOIO_ID, registrar=True)
    ).json()["divergencia_registrada"]

    assert segunda["valor_anterior"] == "A2-G02-P07"
    assert segunda["valor_novo"] == "A2-G02-P08"
    assert segunda["usuario_nome"] == "Ferramenteiro Apoio"

    historico = divergencias(client_isolado, 5)
    assert [d["valor_novo"] for d in historico[:2]] == ["A2-G02-P08", "A2-G02-P07"]


def test_historico_inicial_do_seed(client_isolado):
    historico = divergencias(client_isolado, 13)
    assert len(historico) == 2
    # Mais recente primeiro, e o último valor_novo é a locação atual do item.
    assert historico[0]["valor_novo"] == endereco_atual(client_isolado, 13) == "A4-G01-P02"
    assert historico[0]["valor_anterior"] == historico[1]["valor_novo"] == "A4-G01-P09"
    assert historico[0]["usuario_nome"] == "Ferramenteiro Apoio"
    assert historico[1]["usuario_nome"] == "Ferramenteiro Teste"
    assert all(set(d) == CAMPOS_DIVERGENCIA for d in historico)
    assert all(ISO_UTC.fullmatch(d["data_resolucao"]) for d in historico)


def test_item_sem_divergencias_retorna_lista_vazia(client_isolado):
    assert divergencias(client_isolado, 2) == []


# --------------------------------------------------------------------------- #
# Bloqueio por perfil sem permissão
# --------------------------------------------------------------------------- #

def test_usuario_de_consulta_recebe_403_e_nada_muda(client_isolado):
    qtd_antes = len(divergencias(client_isolado, 1))
    resp = patch_locacao(client_isolado, 1, payload(usuario_id=CONSULTA_ID, registrar=True))

    assert resp.status_code == 403, resp.text
    assert endereco_atual(client_isolado, 1) == "A1-G03-P05"
    assert len(divergencias(client_isolado, 1)) == qtd_antes


def test_usuario_inexistente_e_bloqueado(client_isolado):
    resp = patch_locacao(client_isolado, 1, payload(usuario_id=999))
    assert resp.status_code in (403, 404), resp.text
    assert endereco_atual(client_isolado, 1) == "A1-G03-P05"


def test_sem_usuario_id_e_rejeitado(client_isolado):
    body = payload()
    del body["usuario_id"]
    assert patch_locacao(client_isolado, 1, body).status_code == 422
    assert endereco_atual(client_isolado, 1) == "A1-G03-P05"


# --------------------------------------------------------------------------- #
# Dados inválidos
# --------------------------------------------------------------------------- #

CASOS_INVALIDOS = {
    "armario_vazio": payload(armario=""),
    "gaveta_so_espacos": payload(gaveta="   "),
    "posicao_vazia": payload(posicao=""),
    "posicao_ausente": {"usuario_id": FERRAMENTEIRO_ID, "locacao": {"armario": "A2", "gaveta": "G01"}},
    "locacao_ausente": {"usuario_id": FERRAMENTEIRO_ID, "registrar_divergencia": False},
    "locacao_nula": {"usuario_id": FERRAMENTEIRO_ID, "locacao": None},
    "armario_numerico": payload(armario=2),
    "registrar_divergencia_invalido": {**payload(), "registrar_divergencia": "talvez"},
    "usuario_id_texto": payload(usuario_id="abc"),
}


@pytest.mark.parametrize("body", CASOS_INVALIDOS.values(), ids=CASOS_INVALIDOS.keys())
def test_dados_invalidos_sao_rejeitados_sem_alterar_nada(client_isolado, body):
    qtd_antes = len(divergencias(client_isolado, 1))
    ultima_antes = client_isolado.get("/itens/1/ficha").json()["ultima_atualizacao"]

    resp = patch_locacao(client_isolado, 1, body)

    assert resp.status_code in (400, 422), f"{resp.status_code}: {resp.text}"
    assert endereco_atual(client_isolado, 1) == "A1-G03-P05"
    assert client_isolado.get("/itens/1/ficha").json()["ultima_atualizacao"] == ultima_antes
    assert len(divergencias(client_isolado, 1)) == qtd_antes


def test_campo_vazio_retorna_400_com_mensagem(client_isolado):
    resp = patch_locacao(client_isolado, 1, payload(armario=""))
    assert resp.status_code == 400
    assert "armario" in resp.json()["detail"]


# --------------------------------------------------------------------------- #
# Item inexistente
# --------------------------------------------------------------------------- #

def test_patch_item_inexistente_retorna_404(client_isolado):
    resp = patch_locacao(client_isolado, 9999, payload(registrar=True))
    assert resp.status_code == 404, resp.text


def test_divergencias_item_inexistente_retorna_404(client_isolado):
    assert client_isolado.get("/api/itens/9999/divergencias").status_code == 404


# --------------------------------------------------------------------------- #
# Base fictícia do Incremento 2 (seed)
# --------------------------------------------------------------------------- #

def test_seed_tem_ferramenteiro_e_usuario_de_consulta(base_ficticia):
    usuarios = {u["id"]: u for u in base_ficticia["usuarios"]}
    # Mesmos ids que o seletor de perfil do front usa.
    assert usuarios[FERRAMENTEIRO_ID]["perfil"] == "Ferramenteiro"
    assert usuarios[CONSULTA_ID]["perfil"] == "Usuário de Consulta"


def test_seed_todos_os_itens_tem_ultima_atualizacao(base_ficticia):
    for item in base_ficticia["itens"]:
        assert ISO_UTC.fullmatch(item.get("ultima_atualizacao") or ""), item["id"]


def test_seed_divergencias_iniciais_coerentes(base_ficticia):
    assert len(base_ficticia["divergencias"]) >= 3
    # validar_divergencias já roda no carregamento; aqui só garantimos que não lança.
    seed.validar_divergencias(base_ficticia["divergencias"], base_ficticia["itens"], base_ficticia["usuarios"])


def test_seed_rejeita_divergencia_feita_por_usuario_de_consulta(base_ficticia):
    divs = copy.deepcopy(base_ficticia["divergencias"])
    divs[0]["usuario_id"] = CONSULTA_ID
    with pytest.raises(ValueError):
        seed.validar_divergencias(divs, base_ficticia["itens"], base_ficticia["usuarios"])


def test_seed_rejeita_divergencia_incoerente_com_locacao_atual(base_ficticia):
    divs = copy.deepcopy(base_ficticia["divergencias"])
    divs[0]["valor_novo"] = "Z9-G99-P99"
    with pytest.raises(ValueError):
        seed.validar_divergencias(divs, base_ficticia["itens"], base_ficticia["usuarios"])


def test_seed_rejeita_perfil_desconhecido(base_ficticia):
    usuarios = copy.deepcopy(base_ficticia["usuarios"])
    usuarios[0]["perfil"] = "Administrador"
    with pytest.raises(ValueError):
        seed.validar_usuarios(usuarios)


def test_ficha_exibe_ultima_atualizacao_do_seed(client):
    assert client.get("/itens/1/ficha").json()["ultima_atualizacao"] == "2026-11-18T13:20:00Z"
