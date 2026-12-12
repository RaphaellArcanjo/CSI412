# Consultor de Ferramentas GFER

**SISTEMA:** Consultor de Ferramentas GFER (Gestão de Ferramentaria)  
**CLIENTE:** Equipe de Ferramentaria / Operação Industrial — GFER (cenário acadêmico com base 100% fictícia)  
**EQUIPE:** Raphaell Arcanjo, Isaac Inácio Alves, Itallo Arruda  
**DISCIPLINA:** CSI412 — Engenharia de Software I — 2026/2  

> **Aviso sobre os dados:** Toda a base utilizada neste repositório (`data/itens_ficticios.json`, com 18 itens, 3 usuários, divergências, favoritos e histórico de buscas) é **100% fictícia**. Nenhum código Kardex, Ordem de Produção (OP), estação, locação física, descrição técnica, usuário ou imagem corresponde a dados reais.

---

## -- ACESSO E INSTALAÇÃO --

- **Repositório:** https://github.com/RaphaellArcanjo/CSI412
- **Acesso ao MVP:** Execução local via **Docker Compose** (recomendado) ou via **Python (`.venv`)** conforme o passo a passo abaixo.
  - **Frontend (Docker):** `http://localhost:8080`
  - **Frontend (Python local):** `http://localhost:5500`
  - **API Backend:** `http://localhost:8000` (Swagger UI em `http://localhost:8000/docs` e Healthcheck em `http://localhost:8000/health`)

### Requisitos de software e hardware

- **Hardware mínimo:** Computador com 2 GB de RAM disponíveis, ~500 MB de espaço em disco e navegador web moderno (Chrome, Firefox, Edge ou Safari; suporta visualização desktop e mobile a partir de `360px`).
- **Software (opção Docker — recomendada):**
  - Git
  - Docker Engine + Docker Compose v2
- **Software (opção local sem Docker):**
  - Git
  - Python `3.10+` (com módulo `venv` e `pip`)

### Passo a passo — Opção 1: Docker Compose (recomendado)

1. **Clonar o repositório e acessar a pasta:**
   ```bash
   git clone https://github.com/RaphaellArcanjo/CSI412.git
   cd CSI412
   ```
2. **Subir os containers com as portas padrão (`BACKEND_PORT=8000` e `FRONTEND_PORT=8080`):**
   ```bash
   docker compose up --build -d
   ```
   - O banco SQLite é persistido no volume nomeado `gfer_sqlite_data` e populado automaticamente na primeira subida com `python backend/seed.py --manter`.
   - O serviço `frontend` (Nginx) faz proxy reverso interno das rotas da API (`/api`, `/itens`, `/busca`, `/favoritos`, `/historico-buscas`, `/health`, `/docs`) para `http://backend:8000`, garantindo comunicação entre interface e API independentemente das portas externas escolhidas no host.
3. **Sobrescrever portas (opcional, caso `8000` ou `8080` já estejam em uso na máquina):**
   - **Via linha de comando:**
     ```bash
     BACKEND_PORT=8090 FRONTEND_PORT=3001 docker compose up --build -d
     ```
   - **Ou via arquivo `.env` (ignorado pelo Git):**
     ```bash
     cp .env.example .env
     # Edite BACKEND_PORT e FRONTEND_PORT no arquivo .env e execute:
     docker compose up --build -d
     ```
4. **Acessar a aplicação no navegador:**
   - Interface web: `http://localhost:8080` (ou `http://localhost:<FRONTEND_PORT>`)
   - Documentação interativa da API: `http://localhost:8000/docs` (ou `http://localhost:<BACKEND_PORT>/docs`)
5. **Encerrar o ambiente quando terminar:**
   ```bash
   docker compose down
   ```

### Passo a passo — Opção 2: Execução local com Python (`.venv`)

1. **Clonar o repositório e acessar a pasta:**
   ```bash
   git clone https://github.com/RaphaellArcanjo/CSI412.git
   cd CSI412
   ```
2. **Criar e ativar o ambiente virtual:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```
3. **Instalar as dependências do backend e de testes:**
   ```bash
   pip install -r backend/requirements.txt -r tests/requirements.txt
   ```
4. **Popular o banco SQLite local (`backend/gfer.db`):**
   ```bash
   python backend/seed.py
   ```
   *(Opcional: `python backend/seed.py --manter` insere apenas se o banco estiver vazio.)*
5. **Iniciar a API FastAPI (terminal 1):**
   ```bash
   uvicorn backend.main:app --reload
   ```
6. **Servir o frontend estático (terminal 2):**
   ```bash
   cd frontend
   python3 -m http.server 5500
   ```
7. **Acessar no navegador:** `http://localhost:5500` *(não abra `frontend/index.html` diretamente via `file://` para evitar bloqueios de CORS).*

### Executar a suíte de testes automatizados (`pytest`)

Com o `.venv` ativo na raiz do repositório:

```bash
pytest -v
```

A suíte executa **206 testes automatizados** cobrindo UC01 a UC05 em bancos SQLite temporários isolados (sem alterar o `backend/gfer.db` local).

---

## -- COMO TESTAR --

### Casos de uso implementados

- **UC01 — Consulta Unificada de Ferramentas/Insumos e Ficha Técnica:** busca normalizada em campo único por 8 critérios (OP, estação, locação física, código Kardex, número, código VE, medida de O-ring e descrição), com visualização de ficha técnica em modal e `<<include>>` de registro automático no histórico de buscas.
- **UC02 — Atualização de Locação Física e Registro de Divergências:** alteração das coordenadas (`Armário–Gaveta–Posição`) exclusiva para o perfil `Ferramenteiro`, com registro opcional de divergência e consulta ao histórico de movimentações do item.
- **UC03 — Cadastro de Ferramentas e Insumos:** criação de novos itens no catálogo (com ficha técnica, locação, OP e estação), exclusiva para o perfil `Ferramenteiro`, com validação de duplicidade de código Kardex e disponibilização imediata na busca.
- **UC04 — Gestão de Disponibilidade e Segregação:** alteração de status (`Disponível`, `Indisponível`, `Segregado`) exclusiva para o perfil `Ferramenteiro`, exigindo `motivo_segregacao` para itens indisponíveis/segregados e limpando o motivo ao retornar para `Disponível`.
- **UC05 — Favoritos, Histórico Recente e Rastreabilidade de Buscas:** marcação/alternância de itens favoritos por usuário, painel de acesso rápido (favoritos e buscas recentes) e rastreabilidade de consultas efetuadas.

### Roteiro sugerido para o avaliador

1. **UC01 (Busca Unificada e Ficha Técnica):**
   - Na tela inicial (`http://localhost:8080` ou `http://localhost:5500`), observe a listagem completa dos 18 itens fictícios.
   - Pesquise por termos sem acento, traço ou pontuação (ex.: `op202604`, `retifica 01`, `a1g03p05`, `kdx1020`, `355x265`, `fresa de topo`) e confirme o filtro instantâneo.
   - Clique em um card (ex.: `KDX-1020`) para abrir o modal de **Ficha Técnica** com locação formatada, quantidade padrão, especificações e observações.
   - Pesquise um termo inexistente (`zzz999`) e confirme a mensagem de nenhum item encontrado.
2. **UC02 (Atualização de Locação e Divergências):**
   - No seletor de perfil do topo, selecione **Usuário de Consulta** e confirme que as ações de edição ficam ocultas/bloqueadas (e que chamadas diretas à API retornam HTTP `403`).
   - Alterne o perfil para **Ferramenteiro**, abra a ficha do item `KDX-1020`, altere a locação (ex.: `A2` / `G04` / `P08`) marcando a opção de registrar divergência e salve.
   - Confirme a atualização imediata na lista, na ficha técnica e no histórico de divergências do item.
3. **UC03 (Cadastro de Novo Item):**
   - Com o perfil **Ferramenteiro**, clique em **+ Cadastrar ferramenta/insumo**, preencha um código Kardex inédito (ex.: `KDX-9001`), descrição, tipo (`Ferramenta` ou `Insumo`), quantidade padrão (`1`, `5`, `10` ou `20`), locação completa (`Armário`, `Gaveta`, `Posição`), OP e estação, e salve.
   - Pesquise por `kdx9001` na barra de busca e confirme que o novo item aparece imediatamente.
4. **UC04 (Disponibilidade e Segregação):**
   - Ainda como **Ferramenteiro**, abra a ficha de um item `Disponível` (ex.: `KDX-1020`), altere o status para `Segregado` informando o motivo (ex.: `"Desgaste excessivo na aresta"`) e salve.
   - Verifique o destaque visual do status e do motivo tanto na listagem quanto na ficha técnica; em seguida, retorne o item para `Disponível` e confirme que o motivo de segregação é limpo.
5. **UC05 (Favoritos e Histórico Recente):**
   - Abra a ficha técnica de um ou mais itens e clique em **Favoritar** (ícone de estrela); confira o aparecimento imediato no painel de **Favoritos** (acesso rápido). Clique em um favorito para reabrir a ficha.
   - Realize 2 ou 3 buscas diferentes confirmando com **Enter** ou com o botão **Buscar** (apenas digitar filtra a lista, mas não registra a busca) e observe o registro automático no painel de **Buscas recentes**; clique em uma busca recente para reexecutar a consulta.
   - Alterne o perfil entre **Ferramenteiro** (`usuario_id=1`) e **Usuário de Consulta** (`usuario_id=2`) para verificar que favoritos e histórico são isolados por usuário.

### Dados fictícios disponíveis

Os dados abaixo são carregados automaticamente por `backend/seed.py` a partir de `data/itens_ficticios.json`:

- **Usuários de teste:**
  - `id: 1` — **Ferramenteiro Teste** (`FER-0001`, perfil `Ferramenteiro`) — permissão completa (consulta + edição/cadastro/disponibilidade/favoritos/histórico).
  - `id: 2` — **Usuário de Consulta Teste** (`CON-0001`, perfil `Usuário de Consulta`) — permissão de consulta, favoritos e histórico (edições retornam `403`).
  - `id: 3` — **Ferramenteiro Apoio** (`FER-0002`, perfil `Ferramenteiro`) — disponível para testes via API.
- **Registros de exemplo (18 itens fictícios):**
  - `KDX-1020` (`id: 1`) — Inserto de torneamento CNMG 120408 | `OP-2026-01` | `Usinagem 02` | `A1-G03-P05` | `Disponível` | possui divergência inicial e é favorito inicial do usuário `1`.
  - `KDX-3301` (`id: 8`) — Jogo de O-rings `35.5x2.65mm` | `OP-2026-04` | `A3-G05-P11`.
  - `KDX-5120` (`id: 12`) — Código VE `VE-330` | `Retífica 01`.
  - Itens nos 3 estados de disponibilidade (`Disponível`, `Indisponível` e `Segregado`, com `motivo_segregacao` preenchido nos itens indisponíveis/segregados), além de favoritos e buscas recentes pré-populados para os usuários `1`, `2` e `3`.

---

## -- LIMITAÇÕES CONHECIDAS --

- **Autenticação simplificada (MVP):** não há login com senha ou tokens JWT; a seleção de usuário/perfil (`Ferramenteiro` vs. `Usuário de Consulta`) é simulada no seletor da interface e validada no backend pelo `usuario_id` informado nas requisições.
- **Banco de dados local (SQLite):** projetado para uso local/acadêmico e demonstração do MVP; não é voltado para alta concorrência distribuída em produção.
- **Imagens ilustrativas locais:** todos os itens da base fictícia utilizam imagem placeholder (`/img/placeholder.svg`), sem upload de arquivos reais nem integração com ERP/Kardex externo.
- **Configuração de porta no desenvolvimento local (fora do Docker):** no modo local sem Docker (frontend servido na porta `5500` ou aberto via `file://`), o endereço da API em `frontend/js/app.js` (`API_BASE`) aponta para `http://localhost:8000`; caso o backend ou o frontend sejam executados em outras portas fora do Docker, é necessário ajustar essa constante. No ambiente Docker, o frontend chama a API na mesma origem e o proxy reverso interno do Nginx a encaminha ao backend, funcionando com qualquer porta externa.
- **Fora do escopo do MVP:** controle de estoque quantitativo (entrada/saída de peças), empréstimo/devolução de ferramentas com assinatura, exclusão física de itens do catálogo e relatórios gerenciais exportáveis (PDF/CSV).

---

## -- CONTATO --

- **Raphaell Arcanjo:** raphael.larcanjo@aluno.ufop.edu.br
- **Isaac Inácio Alves:** isaac.alves@aluno.ufop.edu.br
- **Itallo Arruda:** itallo.arruda@aluno.ufop.edu.br
