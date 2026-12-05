"""Testes do Incremento 1: base fictícia, busca nos 8 campos (UC01/H01) e ficha técnica (H02).

Critérios cobertos:
- H01.1  Cada um dos 8 campos encontra a ferramenta certa (com e sem ponto/traço/maiúsculas).
- H01.2 / RNF01  As buscas respondem em até 5 s.
- H01.3  Busca sem resultado retorna lista vazia (o front exibe o aviso).
- H02    Ficha técnica com localização, quantidade padrão, descrição e imagem.
- RNF03  Base 100% fictícia, 15 a 20 itens.
- RNF07  Toda locação tem Armário, Gaveta e Posição.
"""

import re
import time

import pytest
import seed

LIMITE_SEGUNDOS = 5.0

CAMPOS_CONTRATO = {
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
}


def buscar(client, termo: str | None):
    """Faz GET /busca medindo o tempo; falha se passar de 5 s."""
    params = {} if termo is None else {"q": termo}
    inicio = time.perf_counter()
    resp = client.get("/busca", params=params)
    duracao = time.perf_counter() - inicio
    assert resp.status_code == 200, resp.text
    assert duracao < LIMITE_SEGUNDOS, f"Busca '{termo}' levou {duracao:.2f}s (> {LIMITE_SEGUNDOS}s)"
    return resp.json()


def ids(resultados) -> set[int]:
    return {r["id"] for r in resultados}


# --------------------------------------------------------------------------- #
# Base fictícia (seed)
# --------------------------------------------------------------------------- #

def test_seed_tem_entre_15_e_20_itens(itens_ficticios):
    assert 15 <= len(itens_ficticios) <= 20


def test_seed_quantidade_padrao_unidade_ou_kits(itens_ficticios):
    assert {i["quantidade_padrao"] for i in itens_ficticios} <= {1, 5, 10, 20}


def test_seed_locacao_completa_armario_gaveta_posicao(itens_ficticios):
    for item in itens_ficticios:
        loc = item["locacao"]
        assert loc["armario"] and loc["gaveta"] and loc["posicao"], item["id"]


def test_seed_codigos_no_padrao_ficticio(itens_ficticios):
    """RNF03: todos os códigos seguem o padrão inventado pelo grupo (nenhum código real)."""
    for item in itens_ficticios:
        assert re.fullmatch(r"KDX-\d{4}", item["codigo_kardex"]), item
        assert re.fullmatch(r"VE-\d{2,3}", item["codigo_ve"]), item
        assert item["op"] is None or re.fullmatch(r"OP-2026-\d{2}", item["op"]), item


def test_seed_rejeita_quantidade_invalida(itens_ficticios):
    itens = [dict(i) for i in itens_ficticios]
    itens[0]["quantidade_padrao"] = 7
    with pytest.raises(ValueError):
        seed.validar_itens(itens)


def test_seed_rejeita_menos_de_15_itens(itens_ficticios):
    with pytest.raises(ValueError):
        seed.validar_itens(itens_ficticios[:10])


# --------------------------------------------------------------------------- #
# Busca nos 8 campos
# --------------------------------------------------------------------------- #

# (campo, termo como está cadastrado, termo sem ponto/traço/maiúsculas, ids esperados)
CASOS_8_CAMPOS = [
    ("op", "OP-2026-04", "op202604", {7, 8}),
    ("estacao", "Retífica 01", "RETIFICA01", {12, 13}),
    ("locacao", "A1-G03-P05", "a1g03p05", {1}),
    ("kardex", "KDX-1020", "kdx1020", {1}),
    ("numero", "4010", "4010", {10}),
    ("ve", "VE-330", "ve330", {12}),
    ("oring", "35.5x2.65mm", "355X265", {8}),
    ("descricao", "Fresa de topo", "FRESADETOPO", {5}),
]


@pytest.mark.parametrize("campo,termo,_,esperados", CASOS_8_CAMPOS, ids=[c[0] for c in CASOS_8_CAMPOS])
def test_busca_por_campo_formatado(client, campo, termo, _, esperados):
    assert esperados <= ids(buscar(client, termo))


@pytest.mark.parametrize("campo,_,termo,esperados", CASOS_8_CAMPOS, ids=[c[0] for c in CASOS_8_CAMPOS])
def test_busca_por_campo_sem_ponto_traco_e_caixa(client, campo, _, termo, esperados):
    assert esperados <= ids(buscar(client, termo))


def test_busca_kardex_retorna_somente_o_item_certo(client):
    assert ids(buscar(client, "KDX-1020")) == {1}


def test_busca_ignora_maiusculas_minusculas(client):
    assert ids(buscar(client, "kdx-1020")) == ids(buscar(client, "KDX-1020")) == {1}


def test_busca_ignora_acentos(client):
    assert ids(buscar(client, "inspecao 01")) == ids(buscar(client, "Inspeção 01")) == {16, 17}


def test_busca_locacao_com_separadores_diferentes(client):
    for termo in ("A1-G03-P05", "A1 G03 P05", "a1.g03.p05", "A1G03P05"):
        assert ids(buscar(client, termo)) == {1}, termo


def test_busca_sem_resultado_retorna_lista_vazia(client):
    assert buscar(client, "ZZZ-999-inexistente") == []


def test_busca_so_pontuacao_retorna_lista_vazia(client):
    assert buscar(client, " -.- ") == []


def test_busca_vazia_lista_todos(client, itens_ficticios):
    assert len(buscar(client, None)) == len(itens_ficticios)


def test_item_sem_op_nao_quebra_a_busca(client):
    resultado = buscar(client, "KDX-6002")
    assert len(resultado) == 1
    assert resultado[0]["op"] is None


def coordenadas(locacao: dict) -> dict:
    """Só armário/gaveta/posição (o Incremento 2 acrescenta ``endereco_formatado``)."""
    return {k: locacao[k] for k in ("armario", "gaveta", "posicao")}


def test_resultado_segue_contrato_json(client):
    item = buscar(client, "KDX-1020")[0]
    # Contrato do Incremento 1 continua presente (o Incremento 2 só acrescenta campos).
    assert CAMPOS_CONTRATO <= set(item)
    assert coordenadas(item["locacao"]) == {"armario": "A1", "gaveta": "G03", "posicao": "P05"}
    assert item["status_disponibilidade"] == "Disponível"


# --------------------------------------------------------------------------- #
# Tempo de resposta (RNF01: 95% das buscas em até 5 s)
# --------------------------------------------------------------------------- #

def test_95_por_cento_das_buscas_em_ate_5s(client):
    termos = [c[2] for c in CASOS_8_CAMPOS] + [c[3] for c in CASOS_8_CAMPOS] + ["inexistente", ""]
    tempos = []
    for _ in range(5):
        for termo in termos:
            inicio = time.perf_counter()
            assert client.get("/busca", params={"q": termo}).status_code == 200
            tempos.append(time.perf_counter() - inicio)
    tempos.sort()
    p95 = tempos[int(len(tempos) * 0.95) - 1]
    assert p95 < LIMITE_SEGUNDOS, f"p95 = {p95:.3f}s"


# --------------------------------------------------------------------------- #
# Ficha técnica
# --------------------------------------------------------------------------- #

def test_ficha_tecnica_completa(client):
    resp = client.get("/itens/1/ficha")
    assert resp.status_code == 200
    ficha = resp.json()
    assert coordenadas(ficha["locacao"]) == {"armario": "A1", "gaveta": "G03", "posicao": "P05"}
    assert ficha["quantidade_padrao"] == 10
    assert ficha["descricao"].startswith("Inserto de torneamento")
    assert ficha["imagem_url"]
    assert ficha["observacoes_tecnicas"]


def test_ficha_item_indisponivel(client):
    assert client.get("/itens/4/ficha").json()["status_disponibilidade"] == "Indisponível"


def test_ficha_item_inexistente_retorna_404(client):
    assert client.get("/itens/9999/ficha").status_code == 404
