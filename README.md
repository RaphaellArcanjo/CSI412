# Consultor de Ferramentas GFER — Incremento 1 (UC01)

Aplicação web para consulta unificada de ferramentas e insumos de ferramentaria (GFER) e visualização de ficha técnica, desenvolvida na disciplina **CSI412**.

> **Aviso sobre os dados:** Toda a base utilizada neste repositório (`data/itens_ficticios.json`, com 18 itens) é **100% fictícia**. Nenhum código Kardex, Ordem de Produção (OP), estação, locação física, descrição técnica ou imagem corresponde a dados reais.

---

## Escopo Atual Implementado (Incremento 1 — UC01)

O código atual implementa exclusivamente o **Caso de Uso UC01** e a consulta de **Ficha Técnica**:

- **Busca unificada e normalizada em 8 critérios:** pesquisa em campo único por:
  1. **OP** (`codigo_op`, ex.: `OP-2026-01` ou `op202601`)
  2. **Estação** (`nome`, ex.: `Retífica 01` ou `retifica 01`)
  3. **Locação física** (`armario`, `gaveta`, `posicao` individuais ou combinadas, ex.: `A1-G03-P05`, `A1 G03 P05` ou `a1g03p05`)
  4. **Código Kardex** (`codigo_kardex`, ex.: `KDX-1020` ou `kdx1020`)
  5. **Número** (`numero`, ex.: `4010`)
  6. **Código VE** (`codigo_ve`, ex.: `VE-330` ou `ve330`)
  7. **Medida de O-ring** (`medida_oring`, ex.: `35.5x2.65mm` ou `355x265`)
  8. **Descrição** (`descricao`, ex.: `Fresa de topo`)
- **Normalização textual (`gfer_norm`):** ignora diferenças entre maiúsculas/minúsculas, acentuação, espaços, pontos, traços e pontuações na busca.
- **Listagem inicial e status de disponibilidade:** com o campo de busca vazio, lista todos os itens cadastrados ordenados por código Kardex, destacando visualmente itens disponíveis (`Disponível`) e itens segregados/indisponíveis (`Indisponível`, `Em reposição`).
- **Visualização de Ficha Técnica (modal):** ao selecionar um item, exibe imagem ilustrativa (com fallback para `frontend/img/placeholder.svg`), descrição, alerta de indisponibilidade (quando aplicável), locação completa (`Armário–Gaveta–Posição`), quantidade padrão (`1 unidade` ou kits de `5`, `10` ou `20`), códigos de identificação e observações técnicas.
- **Interface responsiva:** layout adaptado para telas desktop e dispositivos móveis (a partir de `360px`, sem rolagem horizontal).

---

## Tecnologias Utilizadas

- **Backend:** Python 3, FastAPI, Uvicorn, SQLAlchemy 2.0 e SQLite (`backend/gfer.db`).
- **Frontend:** HTML5, CSS3 e JavaScript puro (ES6+, sem frameworks externos).
- **Testes:** Pytest e HTTPX (`fastapi.testclient.TestClient`).

---

## Estrutura do Repositório

```text
CSI412/
├── backend/
│   ├── database.py           # Engine SQLite (backend/gfer.db), sessão e init_db()
│   ├── main.py               # Aplicação FastAPI, CORS e rotas HTTP
│   ├── models.py             # Modelos ORM (Locacao, OrdemProducao, Estacao, FerramentaInsumo, FichaTecnica)
│   ├── requirements.txt      # Dependências do backend (fastapi, uvicorn, sqlalchemy)
│   ├── search.py             # Normalização textual, query unificada nos 8 campos e schemas Pydantic
│   └── seed.py               # Validação e carga de dados fictícios no banco SQLite
├── data/
│   └── itens_ficticios.json  # Base 100% fictícia (18 itens) usada pelo seed
├── frontend/
│   ├── css/
│   │   └── styles.css        # Estilos e responsividade
│   ├── img/
│   │   └── placeholder.svg   # Imagem ilustrativa padrão dos itens
│   ├── js/
│   │   └── app.js            # Consumo da API (/itens, /busca, /itens/{id}/ficha) e controle de UI
│   └── index.html            # Página principal de busca e modal da ficha técnica
├── tests/
│   ├── conftest.py           # Fixtures Pytest com banco SQLite temporário isolado
│   ├── requirements.txt      # Dependências de testes (-r ../backend/requirements.txt, pytest, httpx)
│   ├── roteiro_testes_manuais.md # Checklist complementar de validação manual
│   └── test_busca.py         # Testes automatizados do seed, busca nos 8 campos, RNF01 (<5s) e ficha técnica
└── README.md
```

---

## Como Executar o Projeto (a partir de um clone limpo)

### Pré-requisitos

- **Python 3.10+** (com módulo `venv` instalado)
- **Git**

### 1. Clonar o repositório e acessar o diretório

```bash
git clone https://github.com/RaphaellArcanjo/CSI412.git
cd CSI412
```

### 2. Criar e ativar o ambiente virtual Python

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Instalar as dependências

Instale os pacotes listados nos dois arquivos `requirements.txt` presentes no projeto (`backend/requirements.txt` e `tests/requirements.txt`):

```bash
pip install -r backend/requirements.txt -r tests/requirements.txt
```

### 4. Popular o banco de dados SQLite (`seed`)

A partir da **raiz do projeto**, execute o script de carga inicial:

```bash
python backend/seed.py
```

> **Por que este passo é obrigatório?** O arquivo `backend/gfer.db` é ignorado pelo Git (`.gitignore`). Embora a inicialização da API crie as tabelas vazias automaticamente (`init_db()`), é necessário executar `python backend/seed.py` para validar e inserir os itens fictícios de `data/itens_ficticios.json` no banco SQLite.  
> *(Opcional: `python backend/seed.py --manter` preserva os dados existentes caso o banco já esteja populado.)*

### 5. Subir o servidor Backend (API FastAPI)

Com o ambiente virtual ativo e a partir da **raiz do projeto**, inicie o servidor na porta padrão `8000`:

```bash
uvicorn backend.main:app --reload
```

- API disponível em: `http://localhost:8000`
- Documentação interativa (Swagger UI): `http://localhost:8000/docs`

### 6. Servir o Frontend

Em um **segundo terminal**, entre na pasta `frontend/` e suba um servidor HTTP estático (por exemplo, na porta `5500`):

```bash
cd frontend
python3 -m http.server 5500
```

Acesse no navegador: **`http://localhost:5500`**

> **Por que não abrir o `frontend/index.html` diretamente via `file://`?**  
> Abrir o arquivo direto pelo sistema de arquivos (`file:///.../frontend/index.html`) faz o navegador tratar o documento com origem opaca (`Origin: null`), o que pode causar bloqueios de política de mesma origem/CORS nas requisições `fetch()` à API e inconsistências na resolução de caminhos relativos. Servir a pasta `frontend/` via HTTP (`http://localhost:5500`) garante envio adequado de cabeçalhos HTTP e funcionamento consistente da comunicação com o backend.

### Nota sobre Configuração de Portas (`API_BASE`)

No arquivo `frontend/js/app.js`, o endereço base da API é definido pela constante:

```javascript
const API_BASE = location.port === "8000" ? "" : "http://localhost:8000";
```

Por padrão, o frontend envia todas as requisições para `http://localhost:8000`. **Caso a porta `8000` já esteja ocupada na sua máquina** e você inicie o Uvicorn em outra porta (por exemplo, `uvicorn backend.main:app --reload --port 8001`), é obrigatório ajustar a porta correspondente na constante `API_BASE` em `frontend/js/app.js` (ex.: `"http://localhost:8001"`) para que o frontend consiga se comunicar com a API.

---

## Executando os Testes Automatizados

Com o ambiente virtual (`.venv`) ativo e a partir da **raiz do projeto**, execute:

```bash
pytest
```

Para saída detalhada de cada caso de teste:

```bash
pytest -v
```

- Os testes em `tests/test_busca.py` validam as regras do seed (15 a 20 itens, quantidades válidas `{1, 5, 10, 20}`, locação completa e padrão de códigos fictícios), a busca exata e normalizada nos 8 campos, casos de borda (termos inexistentes, apenas pontuação, itens sem OP), tempo de resposta (`p95 < 5s`) e os endpoints de ficha técnica (`200` e `404`).
- A fixture `client` (`tests/conftest.py`) utiliza um banco SQLite temporário isolado, portanto a execução do `pytest` **não altera** nem depende do arquivo `backend/gfer.db` local.
- Há também um roteiro complementar de verificação de interface e responsividade em `tests/roteiro_testes_manuais.md`.

---

## Endpoints da API (`backend/main.py`)

| Método | Rota | Descrição |
| :--- | :--- | :--- |
| `GET` | `/health` | Verificação de saúde da API (`{"status": "ok"}`). |
| `GET` | `/itens` | Lista os itens cadastrados ou filtra pelo parâmetro opcional `q` (`limit` padrão `100`, máx. `500`; `offset` padrão `0`). |
| `GET` | `/busca` | Alias funcional de `/itens` utilizado pelo frontend para pesquisas com `?q=<termo>`. |
| `GET` | `/itens/{item_id}` | Retorna os detalhes completos e a ficha técnica de um item pelo ID (`404` se não existir). |
| `GET` | `/itens/{item_id}/ficha` | Alias funcional de `/itens/{item_id}` utilizado pelo modal de ficha técnica no frontend. |
