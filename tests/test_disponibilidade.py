"""Testes do Incremento 4: gestão de disponibilidade e segregação (UC04).

Contrato combinado pelo grupo:
- PATCH /api/itens/{id}/disponibilidade
  body: {"usuario_id": 1, "status_disponibilidade": "Segregado", "motivo_segregacao": "..."}
- Response: {"id", "codigo_kardex", "status_disponibilidade", "motivo_segregacao", "ultima_atualizacao"}

Cobertura:
- Alteração de status com sucesso (Disponível <-> Segregado <-> Indisponível) e contrato JSON.
- Registro, normalização e limpeza automática de ``motivo_segregacao``.
- Reflexo imediato na busca (/busca, /itens) e na ficha técnica (/itens/{id}/ficha).
- Bloqueio por perfil sem permissão (403) e usuário inexistente (404).
- Validação de status e motivo inválidos sem alterar o banco.
- Item inexistente (404) e integração com item recém-cadastrado (UC03 -> UC04).
- Base fictícia do Incremento 4 (itens nos 3 estados e motivos coerentes).
"""

import copy
import re
from datetime import datetime, timedelta, timezone

import pytest
import seed

FERRAMENTEIRO_ID = 1  # Ferramenteiro Teste
CONSULTA_ID = 2  # Usuário de Consulta Teste
FERRAMENTEIRO_APOIO_ID = 3  # Ferramenteiro Apoio

ISO_UTC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")

CAMPOS_RESPONSE_UC04 = {
    "id",
    "codigo_kardex",
    "status_disponibilidade",
    "motivo_segregacao",
    "ultima_atualizacao",
}


def payload(
    status: str = "Segregado",
    motivo: str | None = "Calibração vencida — bloqueado para uso em linha",
    usuario_id: int = FERRAMENTEIRO_ID,
) -> dict:
    return {
        "usuario_id": usuario_id,
        "status_disponibilidade": status,
        "motivo_segregacao": motivo,
    }


def patch_disponibilidade(client, item_id: int, body: dict, rota: str = "/api/itens/{id}/disponibilidade"):
    return client.patch(rota.format(id=item_id), json=body)


def ficha(client, item_id: int) -> dict:
    resp = client.get(f"/itens/{item_id}/ficha")
    assert resp.status_code == 200, resp.text
    return resp.json()


def agora_utc() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def parse_iso(valor: str) -> datetime:
    return datetime.fromisoformat(valor.replace("Z", "+00:00"))


# --------------------------------------------------------------------------- #
# Alteração de status e registro de motivo_segregacao (UC04)
# --------------------------------------------------------------------------- #

def test_ferramenteiro_segrega_item_e_registra_motivo(client_isolado):
    antes = agora_utc()
    motivo = "Calibração vencida — bloqueado para uso em linha"
    resp = patch_disponibilidade(client_isolado, 1, payload("Segregado", motivo))
    assert resp.status_code == 200, resp.text

    corpo = resp.json()
    assert set(corpo) == CAMPOS_RESPONSE_UC04
    assert corpo["id"] == 1
    assert corpo["codigo_kardex"] == "KDX-1020"
    assert corpo["status_disponibilidade"] == "Segregado"
    assert corpo["motivo_segregacao"] == motivo
    assert ISO_UTC.fullmatch(corpo["ultima_atualizacao"]), corpo["ultima_atualizacao"]
    assert parse_iso(corpo["ultima_atualizacao"]) >= antes - timedelta(seconds=1)


def test_ferramenteiro_apoio_marca_item_como_indisponivel(client_isolado):
    motivo = "Aresta lascada durante a usinagem"
    resp = patch_disponibilidade(
        client_isolado,
        2,
        payload("Indisponível", motivo, usuario_id=FERRAMENTEIRO_APOIO_ID),
    )
    assert resp.status_code == 200, resp.text
    corpo = resp.json()
    assert corpo["status_disponibilidade"] == "Indisponível"
    assert corpo["motivo_segregacao"] == motivo


def test_rota_sem_prefixo_api_tambem_funciona(client_isolado):
    resp = patch_disponibilidade(
        client_isolado,
        1,
        payload("Indisponível", "Quebra na haste"),
        rota="/itens/{id}/disponibilidade",
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status_disponibilidade"] == "Indisponível"


def test_retorno_para_disponivel_limpa_motivo_segregacao(client_isolado):
    # Item 6 começa Segregado com motivo no seed.
    assert ficha(client_isolado, 6)["motivo_segregacao"]

    resp = patch_disponibilidade(client_isolado, 6, payload("Disponível", "texto residual que deve sumir"))
    assert resp.status_code == 200, resp.text
    corpo = resp.json()
    assert corpo["status_disponibilidade"] == "Disponível"
    assert corpo["motivo_segregacao"] is None

    item_ficha = ficha(client_isolado, 6)
    assert item_ficha["status_disponibilidade"] == "Disponível"
    assert item_ficha["motivo_segregacao"] is None


def test_retorno_para_disponivel_aceita_motivo_nulo_ou_ausente(client_isolado):
    resp = patch_disponibilidade(
        client_isolado,
        4,
        {"usuario_id": FERRAMENTEIRO_ID, "status_disponibilidade": "Disponível"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status_disponibilidade"] == "Disponível"
    assert resp.json()["motivo_segregacao"] is None


@pytest.mark.parametrize(
    "entrada,esperado",
    [
        ("segregado", "Segregado"),
        ("  SEGREGADO ", "Segregado"),
        ("indisponivel", "Indisponível"),
        ("Indisponível", "Indisponível"),
    ],
)
def test_normaliza_caixa_acentos_e_espacos_no_status_e_motivo(client_isolado, entrada, esperado):
    resp = patch_disponibilidade(client_isolado, 1, payload(entrada, "  Desgaste   excessivo  "))
    assert resp.status_code == 200, resp.text
    assert resp.json()["status_disponibilidade"] == esperado
    assert resp.json()["motivo_segregacao"] == "Desgaste excessivo"


def test_ultima_atualizacao_avanca_apos_alterar_status(client_isolado):
    antes = ficha(client_isolado, 5)["ultima_atualizacao"]
    depois = patch_disponibilidade(
        client_isolado, 5, payload("Segregado", "Trinca identificada na inspeção")
    ).json()["ultima_atualizacao"]
    assert depois != antes
    assert parse_iso(depois) > parse_iso(antes)


# --------------------------------------------------------------------------- #
# Reflexo imediato na busca e na ficha
# --------------------------------------------------------------------------- #

def test_alteracao_reflete_na_hora_na_busca_e_na_ficha(client_isolado):
    motivo = "Bloqueio operacional — mandril em manutenção"
    resp = patch_disponibilidade(client_isolado, 5, payload("Segregado", motivo))
    assert resp.status_code == 200
    atualizado = resp.json()

    # Busca por código Kardex e listagem geral trazem o novo status/motivo/timestamp.
    resultados_busca = client_isolado.get("/busca", params={"q": "kdx2040"}).json()
    assert len(resultados_busca) == 1
    item_busca = resultados_busca[0]
    assert item_busca["status_disponibilidade"] == "Segregado"
    assert item_busca["motivo_segregacao"] == motivo
    assert item_busca["ultima_atualizacao"] == atualizado["ultima_atualizacao"]

    itens_lista = {i["id"]: i for i in client_isolado.get("/itens").json()}
    assert itens_lista[5]["status_disponibilidade"] == "Segregado"
    assert itens_lista[5]["motivo_segregacao"] == motivo

    # Ficha técnica (ambas as rotas) reflete exatamente o mesmo estado.
    for rota in ("/itens/5/ficha", "/api/itens/5/ficha"):
        detalhe = client_isolado.get(rota).json()
        assert detalhe["status_disponibilidade"] == "Segregado"
        assert detalhe["motivo_segregacao"] == motivo
        assert detalhe["ultima_atualizacao"] == atualizado["ultima_atualizacao"]


def test_fluxo_completo_cadastro_depois_segregacao(client_isolado):
    """Item cadastrado no UC03 pode ser segregado e reativado no UC04."""
    criado = client_isolado.post(
        "/api/itens",
        json={
            "usuario_id": FERRAMENTEIRO_ID,
            "codigo_kardex": "KDX-1099",
            "descricao": "Broca escalonada Ø 12mm",
            "tipo_item": "Ferramenta",
            "quantidade_padrao": 1,
            "status_disponibilidade": "Disponível",
            "locacao": {"armario": "A2", "gaveta": "G01", "posicao": "P04"},
        },
    )
    assert criado.status_code == 201, criado.text
    novo_id = criado.json()["item"]["id"]

    seg = patch_disponibilidade(client_isolado, novo_id, payload("Segregado", "Quebra de ponta no setup"))
    assert seg.status_code == 200, seg.text
    assert seg.json()["codigo_kardex"] == "KDX-1099"
    assert ficha(client_isolado, novo_id)["status_disponibilidade"] == "Segregado"
    assert ficha(client_isolado, novo_id)["motivo_segregacao"] == "Quebra de ponta no setup"


# --------------------------------------------------------------------------- #
# Bloqueio por perfil sem permissão e recursos inexistentes
# --------------------------------------------------------------------------- #

def test_usuario_de_consulta_recebe_403_e_nao_altera_item(client_isolado):
    estado_antes = ficha(client_isolado, 1)
    resp = patch_disponibilidade(
        client_isolado,
        1,
        payload("Segregado", "Tentativa sem permissão", usuario_id=CONSULTA_ID),
    )
    assert resp.status_code == 403, resp.text
    estado_depois = ficha(client_isolado, 1)
    assert estado_depois["status_disponibilidade"] == estado_antes["status_disponibilidade"] == "Disponível"
    assert estado_depois["motivo_segregacao"] is None
    assert estado_depois["ultima_atualizacao"] == estado_antes["ultima_atualizacao"]


def test_usuario_inexistente_retorna_404_e_nao_altera_item(client_isolado):
    estado_antes = ficha(client_isolado, 1)
    resp = patch_disponibilidade(client_isolado, 1, payload("Segregado", "Motivo válido", usuario_id=999))
    assert resp.status_code == 404, resp.text
    assert ficha(client_isolado, 1)["status_disponibilidade"] == estado_antes["status_disponibilidade"]


def test_item_inexistente_retorna_404(client_isolado):
    resp = patch_disponibilidade(client_isolado, 9999, payload("Segregado", "Motivo válido"))
    assert resp.status_code == 404, resp.text


# --------------------------------------------------------------------------- #
# Validação de status e motivo inválidos
# --------------------------------------------------------------------------- #

CASOS_INVALIDOS = {
    "segregado_sem_motivo_nulo": payload("Segregado", None),
    "segregado_motivo_vazio": payload("Segregado", ""),
    "segregado_motivo_so_espacos": payload("Segregado", "   "),
    "segregado_sem_campo_motivo": {"usuario_id": FERRAMENTEIRO_ID, "status_disponibilidade": "Segregado"},
    "indisponivel_sem_motivo_nulo": payload("Indisponível", None),
    "indisponivel_motivo_vazio": payload("Indisponível", "  "),
    "status_desconhecido": payload("Em reposição", "Aguardando compra"),
    "status_quebrado_nao_aceito": payload("Quebrado", "Quebrou na máquina"),
    "status_vazio": payload("", "Motivo"),
    "status_so_espacos": payload("   ", "Motivo"),
    "status_ausente": {"usuario_id": FERRAMENTEIRO_ID, "motivo_segregacao": "Motivo"},
    "usuario_id_ausente": {"status_disponibilidade": "Disponível"},
    "usuario_id_booleano": payload("Disponível", None, usuario_id=True),
    "usuario_id_texto": payload("Disponível", None, usuario_id="abc"),
    "motivo_numerico": {"usuario_id": FERRAMENTEIRO_ID, "status_disponibilidade": "Segregado", "motivo_segregacao": 123},
}


@pytest.mark.parametrize("body", CASOS_INVALIDOS.values(), ids=CASOS_INVALIDOS.keys())
def test_status_ou_motivo_invalidos_sao_rejeitados_sem_alterar_banco(client_isolado, body):
    antes = ficha(client_isolado, 1)
    resp = patch_disponibilidade(client_isolado, 1, body)

    assert resp.status_code in (400, 422), f"{resp.status_code}: {resp.text}"
    depois = ficha(client_isolado, 1)
    assert depois["status_disponibilidade"] == antes["status_disponibilidade"]
    assert depois["motivo_segregacao"] == antes["motivo_segregacao"]
    assert depois["ultima_atualizacao"] == antes["ultima_atualizacao"]


def test_segregar_sem_motivo_retorna_400_citando_o_campo(client_isolado):
    resp = patch_disponibilidade(client_isolado, 1, payload("Segregado", ""))
    assert resp.status_code == 400
    assert "motivo_segregacao" in resp.json()["detail"]


def test_status_invalido_retorna_400_citando_o_campo(client_isolado):
    resp = patch_disponibilidade(client_isolado, 1, payload("Perdido", "Sumiu"))
    assert resp.status_code == 400
    assert "status_disponibilidade" in resp.json()["detail"]


# --------------------------------------------------------------------------- #
# Base fictícia do Incremento 4 (seed)
# --------------------------------------------------------------------------- #

def test_seed_possui_itens_nos_tres_estados_com_motivo_coerente(base_ficticia):
    itens = base_ficticia["itens"]
    assert {i["status_disponibilidade"] for i in itens} == {"Disponível", "Indisponível", "Segregado"}
    for item in itens:
        if item["status_disponibilidade"] == "Disponível":
            assert not (item.get("motivo_segregacao") or "").strip(), item["id"]
        else:
            assert (item.get("motivo_segregacao") or "").strip(), item["id"]


def test_seed_rejeita_item_segregado_sem_motivo(base_ficticia):
    itens = copy.deepcopy(base_ficticia["itens"])
    itens[0]["status_disponibilidade"] = "Segregado"
    itens[0]["motivo_segregacao"] = ""
    with pytest.raises(ValueError):
        seed.validar_itens(itens)


def test_seed_rejeita_item_disponivel_com_motivo(base_ficticia):
    itens = copy.deepcopy(base_ficticia["itens"])
    itens[0]["status_disponibilidade"] = "Disponível"
    itens[0]["motivo_segregacao"] = "Motivo sobrando"
    with pytest.raises(ValueError):
        seed.validar_itens(itens)


def test_busca_e_ficha_do_seed_exibem_motivo_segregacao(client):
    item_segregado = client.get("/busca", params={"q": "kdx2041"}).json()[0]
    assert item_segregado["status_disponibilidade"] == "Segregado"
    assert item_segregado["motivo_segregacao"]

    ficha_segregada = ficha(client, 6)
    assert ficha_segregada["status_disponibilidade"] == "Segregado"
    assert ficha_segregada["motivo_segregacao"] == item_segregado["motivo_segregacao"]

    ficha_disponivel = ficha(client, 1)
    assert ficha_disponivel["status_disponibilidade"] == "Disponível"
    assert ficha_disponivel["motivo_segregacao"] is None
