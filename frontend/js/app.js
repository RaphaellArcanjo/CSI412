/* Consultor de Ferramentas GFER — tela de busca (UC01) */

// Endereço da API (backend FastAPI). Se a página for servida pelo próprio
// backend (porta 8000), usa o mesmo endereço; senão, aponta para localhost:8000.
const API_BASE = location.port === "8000" ? "" : "http://localhost:8000";

const form = document.getElementById("form-busca");
const campo = document.getElementById("campo-busca");
const statusEl = document.getElementById("status-busca");
const lista = document.getElementById("lista-resultados");

/* ---------- Perfil (Incremento 2) ---------- */

// Usuários fictícios do seed. O usuario_id vai no PATCH de locação;
// o backend é quem valida de verdade se o perfil é Ferramenteiro.
const PERFIS = {
  consulta: { usuario_id: 2, nome: "Usuário de Consulta" },
  ferramenteiro: { usuario_id: 1, nome: "Ferramenteiro" },
};

const seletorPerfil = document.getElementById("seletor-perfil");

function perfilAtual() {
  return PERFIS[seletorPerfil.value] ? seletorPerfil.value : "consulta";
}

function aplicarPerfil() {
  document.body.classList.toggle("perfil-ferramenteiro", perfilAtual() === "ferramenteiro");
  try { localStorage.setItem("gfer-perfil", perfilAtual()); } catch { /* sem localStorage */ }
}

try {
  const salvo = localStorage.getItem("gfer-perfil");
  if (PERFIS[salvo]) seletorPerfil.value = salvo;
} catch { /* sem localStorage */ }
aplicarPerfil();
seletorPerfil.addEventListener("change", aplicarPerfil);

let controladorAtual = null; // cancela a busca anterior se o usuário digitar de novo
let timerDigitacao = null;

/* ---------- Funções auxiliares ---------- */

function formatarLocacao(locacao) {
  if (!locacao) return "Sem locação";
  return `${locacao.armario}–${locacao.gaveta}–${locacao.posicao}`;
}

function estaDisponivel(item) {
  const status = (item.status_disponibilidade || "").toLowerCase();
  return status.startsWith("dispon");
}

// Cria um elemento com classe e texto (textContent evita injeção de HTML)
function el(tag, classe, texto) {
  const e = document.createElement(tag);
  if (classe) e.className = classe;
  if (texto !== undefined) e.textContent = texto;
  return e;
}

function mostrarStatus(texto, erro = false) {
  statusEl.textContent = texto;
  statusEl.classList.toggle("status--erro", erro);
}

/* ---------- Montagem da lista ---------- */

function montarCodigos(item) {
  const span = el("span", "item__codigos");
  const campos = [
    ["Kardex", item.codigo_kardex],
    ["Nº", item.numero],
    ["VE", item.codigo_ve],
    ["O-ring", item.medida_oring],
  ].filter(([, valor]) => valor);

  campos.forEach(([rotulo, valor], i) => {
    if (i > 0) span.append(" · ");
    span.append(el("b", null, rotulo), ` ${valor}`);
  });
  return span;
}

function montarItem(item) {
  const disponivel = estaDisponivel(item);

  const botao = el("button", "item" + (disponivel ? "" : " item--indisponivel"));
  botao.type = "button";
  botao.dataset.id = item.id;

  const badge = disponivel
    ? el("span", "badge badge--ok", "Disponível")
    : el("span", "badge badge--alerta", `${item.status_disponibilidade || "Indisponível"} — segregado`);

  const rodape = el("span", "item__rodape");
  rodape.append(badge, el("span", "locacao", formatarLocacao(item.locacao)));

  botao.append(el("span", "item__desc", item.descricao), montarCodigos(item), rodape);

  const li = el("li");
  li.append(botao);
  return li;
}

function renderizarLista(itens) {
  lista.replaceChildren();
  if (itens.length === 0) {
    lista.append(el("li", "vazio", "Nenhuma ferramenta encontrada para o critério informado."));
    return;
  }
  lista.append(...itens.map(montarItem));
}

/* ---------- Busca na API ---------- */

async function buscar(termo) {
  if (controladorAtual) controladorAtual.abort();
  controladorAtual = new AbortController();

  const termoLimpo = termo.trim();
  const url = termoLimpo
    ? `${API_BASE}/busca?q=${encodeURIComponent(termoLimpo)}`
    : `${API_BASE}/itens`;

  mostrarStatus("Buscando...");
  const inicio = performance.now();

  try {
    const resposta = await fetch(url, { signal: controladorAtual.signal });
    if (!resposta.ok) throw new Error(`HTTP ${resposta.status}`);
    let itens = await resposta.json();
    const ms = Math.round(performance.now() - inicio);

    if (!termoLimpo) {
      // UC01 2a: termo vazio lista os itens ordenados por código
      itens.sort((a, b) => (a.codigo_kardex || "").localeCompare(b.codigo_kardex || "", "pt-BR", { numeric: true }));
      mostrarStatus(`Digite um termo para buscar. Mostrando todos os ${itens.length} itens por código.`);
    } else {
      const plural = itens.length === 1 ? "item encontrado" : "itens encontrados";
      mostrarStatus(`${itens.length} ${plural} em ${ms} ms`);
    }
    renderizarLista(itens);
  } catch (erro) {
    if (erro.name === "AbortError") return; // busca substituída por outra mais nova
    lista.replaceChildren();
    mostrarStatus("Não foi possível conectar à API. Verifique se o backend está rodando.", true);
    console.error(erro);
  }
}

/* ---------- Ficha Técnica (modal) ---------- */

const modal = document.getElementById("modal-ficha");
const fichaConteudo = document.getElementById("ficha-conteudo");
const IMAGEM_PADRAO = "img/placeholder.svg";

function formatarQuantidade(qtd) {
  if (!qtd) return "Não informada";
  return qtd === 1 ? "1 unidade" : `Kit com ${qtd}`;
}

// "/img/item1.png" vira "img/item1.png" para funcionar relativo à pasta do frontend
function resolverImagem(url) {
  if (!url) return IMAGEM_PADRAO;
  return url.startsWith("/") ? url.slice(1) : url;
}

function montarDestaque(rotulo, valor) {
  const div = el("div", "destaque");
  div.append(el("span", "destaque__rotulo", rotulo), el("span", "destaque__valor", valor));
  return div;
}

function montarFicha(item) {
  const ficha = el("div", "ficha");

  const img = el("img", "ficha__img");
  img.src = resolverImagem(item.imagem_url);
  img.alt = `Imagem ilustrativa: ${item.descricao}`;
  img.addEventListener("error", () => { img.src = IMAGEM_PADRAO; }, { once: true });
  ficha.append(img, el("p", "ficha__desc", item.descricao));

  if (!estaDisponivel(item)) {
    ficha.append(el("div", "ficha__alerta",
      `Atenção: item ${item.status_disponibilidade || "indisponível"} — segregado para manutenção ou afiação. Não entregar no balcão.`));
  }

  const destaques = el("div", "ficha__destaques");
  destaques.append(
    montarDestaque("Locação (Armário–Gaveta–Posição)", formatarLocacao(item.locacao)),
    montarDestaque("Quantidade padrão", formatarQuantidade(item.quantidade_padrao)),
  );
  ficha.append(destaques);

  const dados = el("dl", "ficha__dados");
  [
    ["Kardex", item.codigo_kardex],
    ["Número", item.numero],
    ["Código VE", item.codigo_ve],
    ["O-ring", item.medida_oring],
    ["OP", item.op],
    ["Estação", item.estacao],
    ["Status", item.status_disponibilidade],
  ]
    .filter(([, valor]) => valor)
    .forEach(([rotulo, valor]) => dados.append(el("dt", null, rotulo), el("dd", null, valor)));
  ficha.append(dados);

  if (item.observacoes_tecnicas) {
    ficha.append(el("p", "ficha__obs", item.observacoes_tecnicas));
  }
  return ficha;
}

async function abrirFicha(id) {
  fichaConteudo.replaceChildren(el("p", "status", "Carregando ficha técnica..."));
  modal.showModal();

  try {
    const resposta = await fetch(`${API_BASE}/itens/${encodeURIComponent(id)}/ficha`);
    if (resposta.status === 404) throw new Error("Item não encontrado.");
    if (!resposta.ok) throw new Error(`HTTP ${resposta.status}`);
    const item = await resposta.json();
    fichaConteudo.replaceChildren(montarFicha(item));
  } catch (erro) {
    fichaConteudo.replaceChildren(el("p", "status status--erro", "Não foi possível carregar a ficha técnica."));
    console.error(erro);
  }
}

// Fecha ao clicar fora da caixa (no fundo escurecido)
modal.addEventListener("click", (evento) => {
  if (evento.target === modal) modal.close();
});

/* ---------- Eventos ---------- */

// Busca enquanto digita (espera 300 ms sem digitar)
campo.addEventListener("input", () => {
  clearTimeout(timerDigitacao);
  timerDigitacao = setTimeout(() => buscar(campo.value), 300);
});

// Enter ou botão "Buscar": busca na hora
form.addEventListener("submit", (evento) => {
  evento.preventDefault();
  clearTimeout(timerDigitacao);
  buscar(campo.value);
});

// Clique em um item da lista abre a ficha técnica
lista.addEventListener("click", (evento) => {
  const botao = evento.target.closest(".item");
  if (botao) abrirFicha(botao.dataset.id);
});

// Ao abrir a página, já mostra a lista completa
buscar("");
