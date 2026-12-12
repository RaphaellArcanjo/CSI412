/* Consultor de Ferramentas GFER — tela de busca (UC01) */

// Endereço da API (backend FastAPI).
// - Execução local (frontend em python -m http.server 5500 ou aberto via file://):
//   chama o backend direto em localhost:8000.
// - Docker (Nginx faz proxy reverso da API) ou qualquer outra origem: usa a mesma
//   origem da página, funcionando com qualquer porta externa.
const API_BASE = location.protocol === "file:" || location.port === "5500"
  ? "http://localhost:8000"
  : "";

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

// UC04: cada status tem sua cor e seu texto de alerta
// "disponivel" (verde), "indisponivel" (vermelho), "segregado" (laranja)
function tipoStatus(item) {
  const status = (item.status_disponibilidade || "")
    .normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  if (status.startsWith("dispon")) return "disponivel";
  if (status.startsWith("segreg")) return "segregado";
  return "indisponivel";
}

function montarBadge(item) {
  const tipo = tipoStatus(item);
  const texto = item.status_disponibilidade || "Indisponível";
  return el("span", `badge badge--${tipo}`, texto);
}

function textoAlertaStatus(item) {
  const tipo = tipoStatus(item);
  const motivo = item.motivo_segregacao ? ` Motivo: ${item.motivo_segregacao}.` : "";
  if (tipo === "segregado") return `Item SEGREGADO — bloqueado para uso.${motivo} Não entregar no balcão.`;
  return `Item INDISPONÍVEL.${motivo} Não entregar no balcão.`;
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
  const tipo = tipoStatus(item);

  const botao = el("button", `item item--${tipo}`);
  botao.type = "button";
  botao.dataset.id = item.id;

  const rodape = el("span", "item__rodape");
  rodape.append(montarBadge(item), el("span", "locacao", formatarLocacao(item.locacao)));

  botao.append(el("span", "item__desc", item.descricao), montarCodigos(item), rodape);

  // Motivo aparece no card para quem está no balcão ver sem abrir a ficha
  if (tipo !== "disponivel" && item.motivo_segregacao) {
    botao.append(el("span", "item__motivo", `Motivo: ${item.motivo_segregacao}`));
  }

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

// registrar = true só em buscas confirmadas (Enter, botão ou busca recente):
// manda o usuario_id para o backend registrar no histórico (<<include>> do UC01)
async function buscar(termo, { registrar = false } = {}) {
  if (controladorAtual) controladorAtual.abort();
  controladorAtual = new AbortController();

  const termoLimpo = termo.trim();
  const usuario = registrar ? `&usuario_id=${encodeURIComponent(usuarioAtualId())}` : "";
  const url = termoLimpo
    ? `${API_BASE}/busca?q=${encodeURIComponent(termoLimpo)}${usuario}`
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
    if (registrar && termoLimpo) carregarHistorico(); // mostra a busca que acabou de ser registrada
  } catch (erro) {
    if (erro.name === "AbortError") return; // busca substituída por outra mais nova
    lista.replaceChildren();
    mostrarStatus("Não foi possível conectar à API. Verifique se o backend está rodando.", true);
    console.error(erro);
  }
}

/* ---------- Favoritos (UC05) ---------- */

// Rotas do UC05 (backend do Raphaell). Se ele usar outros caminhos, troque só aqui.
const ROTAS_UC05 = {
  favoritos: (usuarioId) => `/api/favoritos?usuario_id=${encodeURIComponent(usuarioId)}`,
  alternarFavorito: () => "/api/favoritos/alternar", // POST /api/favoritos só adiciona; /alternar marca e desmarca
  historico: (usuarioId) => `/api/historico-buscas?usuario_id=${encodeURIComponent(usuarioId)}`,
};

const listaFavoritos = document.getElementById("lista-favoritos");
let favoritosIds = new Set();

function usuarioAtualId() {
  return PERFIS[perfilAtual()].usuario_id;
}

// Aceita tanto a lista de itens quanto registros { item_id, item: {...} }
function normalizarFavorito(registro) {
  const item = registro.item || registro;
  return { ...item, id: item.id ?? registro.item_id };
}

function montarChip(texto, titulo, aoClicar) {
  const li = el("li");
  const chip = el("button", "chip", texto);
  chip.type = "button";
  if (titulo) chip.title = titulo;
  chip.addEventListener("click", aoClicar);
  li.append(chip);
  return li;
}

function renderizarFavoritos(favoritos) {
  if (favoritos === null) {
    listaFavoritos.replaceChildren(el("li", "rapido__vazio", "Favoritos indisponíveis no momento."));
    return;
  }
  if (favoritos.length === 0) {
    listaFavoritos.replaceChildren(el("li", "rapido__vazio", "Nenhum favorito ainda. Abra uma ficha e toque em Favoritar."));
    return;
  }
  listaFavoritos.replaceChildren(...favoritos.map((f) => {
    const rotulo = [f.codigo_kardex, f.locacao && formatarLocacao(f.locacao)].filter(Boolean).join(" · ");
    return montarChip(rotulo || `Item ${f.id}`, f.descricao, () => abrirFicha(f.id));
  }));
}

async function carregarFavoritos() {
  try {
    const resposta = await fetch(`${API_BASE}${ROTAS_UC05.favoritos(usuarioAtualId())}`);
    if (!resposta.ok) throw new Error(`HTTP ${resposta.status}`);
    const favoritos = (await resposta.json()).map(normalizarFavorito);
    favoritosIds = new Set(favoritos.map((f) => f.id));
    renderizarFavoritos(favoritos);
  } catch (erro) {
    console.error(erro);
    renderizarFavoritos(null);
  }
}

function atualizarBotaoFavorito(botao, favorito) {
  // Ícone de estrela em SVG (preenchida quando é favorito, via CSS)
  botao.innerHTML = '<svg class="icone" viewBox="0 0 24 24" aria-hidden="true"><path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1 6.2L12 17.3 6.5 20.2l1-6.2L3 9.6l6.2-.9z"/></svg>';
  botao.append(favorito ? " Favorito" : " Favoritar");
  botao.setAttribute("aria-pressed", String(favorito));
  botao.classList.toggle("favorito--ativo", favorito);
}

function montarBotaoFavorito(item) {
  const botao = el("button", "favorito");
  botao.type = "button";
  atualizarBotaoFavorito(botao, favoritosIds.has(item.id));

  botao.addEventListener("click", async () => {
    botao.disabled = true;
    try {
      const resposta = await fetch(`${API_BASE}${ROTAS_UC05.alternarFavorito()}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ usuario_id: usuarioAtualId(), item_id: item.id }),
      });
      if (!resposta.ok) throw new Error(`HTTP ${resposta.status}`);
      await carregarFavoritos(); // a lista do backend é a fonte da verdade
      atualizarBotaoFavorito(botao, favoritosIds.has(item.id));
    } catch (erro) {
      console.error(erro);
      botao.textContent = "Erro ao favoritar — tente de novo";
    } finally {
      botao.disabled = false;
    }
  });
  return botao;
}

/* ---------- Histórico recente de buscas (UC05) ---------- */

const listaRecentes = document.getElementById("lista-recentes");
const LIMITE_RECENTES = 10; // UC05: últimas 10 consultas, da mais recente para a mais antiga

// Remove termos repetidos (KDX-1020 e kdx1020 contam como o mesmo) e limita a 10
function filtrarRecentes(registros) {
  const vistos = new Set();
  return [...registros]
    .sort((a, b) => String(b.consultado_em || "").localeCompare(String(a.consultado_em || "")))
    .filter((r) => {
      const chave = (r.termo_busca || "").toLowerCase().replace(/[^a-z0-9]/g, "");
      if (!chave || vistos.has(chave)) return false;
      vistos.add(chave);
      return true;
    })
    .slice(0, LIMITE_RECENTES);
}

function renderizarRecentes(registros) {
  if (registros === null) {
    listaRecentes.replaceChildren(el("li", "rapido__vazio", "Histórico indisponível no momento."));
    return;
  }
  if (registros.length === 0) {
    listaRecentes.replaceChildren(el("li", "rapido__vazio", "Nenhuma busca recente."));
    return;
  }
  listaRecentes.replaceChildren(...registros.map((r) => {
    const total = Number.isInteger(r.total_resultados) ? ` (${r.total_resultados})` : "";
    const quando = formatarDataHora(r.consultado_em);
    return montarChip(`${r.termo_busca}${total}`, quando ? `Buscado em ${quando}` : "", () => {
      campo.value = r.termo_busca;
      buscar(r.termo_busca, { registrar: true });
    });
  }));
}

async function carregarHistorico() {
  try {
    const resposta = await fetch(`${API_BASE}${ROTAS_UC05.historico(usuarioAtualId())}`);
    if (!resposta.ok) throw new Error(`HTTP ${resposta.status}`);
    renderizarRecentes(filtrarRecentes(await resposta.json()));
  } catch (erro) {
    console.error(erro);
    renderizarRecentes(null);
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
  img.src = resolverImagem(item.imagem_url || item.ficha_tecnica?.url_imagem_ilustrativa);
  img.alt = `Imagem ilustrativa: ${item.descricao}`;
  img.addEventListener("error", () => { img.src = IMAGEM_PADRAO; }, { once: true });
  ficha.append(img, el("p", "ficha__desc", item.descricao), montarBotaoFavorito(item));

  if (!estaDisponivel(item)) {
    ficha.append(el("div", `ficha__alerta ficha__alerta--${tipoStatus(item)}`, textoAlertaStatus(item)));
  }

  const destaques = el("div", "ficha__destaques");
  destaques.append(
    montarDestaque("Locação (Armário–Gaveta–Posição)", formatarLocacao(item.locacao)),
    montarDestaque("Quantidade padrão", formatarQuantidade(item.quantidade_padrao)),
  );
  ficha.append(destaques, montarEdicaoLocacao(item), montarEdicaoStatus(item));

  const dados = el("dl", "ficha__dados");
  [
    ["Tipo", item.tipo_item],
    ["Kardex", item.codigo_kardex],
    ["Número", item.numero],
    ["Código VE", item.codigo_ve],
    ["O-ring", item.medida_oring],
    ["OP", item.op],
    ["Estação", item.estacao],
    ["Especificações", item.ficha_tecnica?.especificacoes_medidas],
    ["Status", item.status_disponibilidade],
    ["Última atualização", formatarDataHora(item.ultima_atualizacao) || "Sem registro"],
  ]
    .filter(([, valor]) => valor)
    .forEach(([rotulo, valor]) => dados.append(el("dt", null, rotulo), el("dd", null, valor)));
  ficha.append(dados);

  if (item.observacoes_tecnicas) {
    ficha.append(el("p", "ficha__obs", item.observacoes_tecnicas));
  }
  return ficha;
}

/* ---------- Última atualização e divergências ---------- */

// "2026-12-03T14:30:00Z" -> "03/12/2026 11:30" (no fuso do navegador)
function formatarDataHora(iso) {
  if (!iso) return null;
  const data = new Date(iso);
  if (Number.isNaN(data.getTime())) return iso;
  return data.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

function montarHistorico(divergencias) {
  const secao = el("section", "historico");
  secao.append(el("h3", "historico__titulo", "Divergências de locação resolvidas"));

  if (divergencias === null) {
    secao.append(el("p", "historico__vazio", "Histórico indisponível no momento."));
    return secao;
  }
  if (divergencias.length === 0) {
    secao.append(el("p", "historico__vazio", "Nenhuma divergência registrada para este item."));
    return secao;
  }

  const ul = el("ul", "historico__lista");
  divergencias.forEach((d) => {
    const li = el("li", "historico__item");
    const troca = el("span", "historico__troca");
    troca.append(
      el("span", "locacao", d.valor_anterior || "—"),
      " → ",
      el("span", "locacao", d.valor_novo),
    );
    const meta = [formatarDataHora(d.data_resolucao), d.usuario_nome && `por ${d.usuario_nome}`]
      .filter(Boolean).join(" · ");
    li.append(troca, el("span", "historico__meta", meta));
    ul.append(li);
  });
  secao.append(ul);
  return secao;
}

// Falha no histórico não impede a ficha de abrir: retorna null
async function carregarDivergencias(id) {
  try {
    const resposta = await fetch(`${API_BASE}/api/itens/${encodeURIComponent(id)}/divergencias`);
    if (!resposta.ok) throw new Error(`HTTP ${resposta.status}`);
    return await resposta.json();
  } catch (erro) {
    console.error(erro);
    return null;
  }
}

/* ---------- Alterar disponibilidade / segregação (UC04, só Ferramenteiro) ---------- */

const STATUS_OPCOES = ["Disponível", "Indisponível", "Segregado"];

function montarEdicaoStatus(item) {
  const secao = el("section", "edicao so-ferramenteiro");
  const botaoAbrir = el("button", "botao botao--secundario", "Alterar disponibilidade");
  botaoAbrir.type = "button";

  const formStatus = el("form", "edicao__form");
  formStatus.hidden = true;
  formStatus.noValidate = true;

  const campoStatus = el("label", "campo");
  const select = el("select", "campo__input campo__input--livre");
  select.name = "status_disponibilidade";
  STATUS_OPCOES.forEach((s) => select.append(el("option", null, s)));
  select.value = STATUS_OPCOES.includes(item.status_disponibilidade) ? item.status_disponibilidade : "Indisponível";
  campoStatus.append(el("span", "campo__rotulo", "Novo status"), select);

  // Motivo: obrigatório quando o item sai de "Disponível"
  const campoMotivo = el("label", "campo");
  const motivo = el("textarea", "campo__input campo__input--livre");
  motivo.name = "motivo_segregacao";
  motivo.rows = 2;
  motivo.maxLength = 255;
  motivo.placeholder = "Ex.: Calibração vencida — bloqueado para uso em linha";
  motivo.value = item.motivo_segregacao || "";
  campoMotivo.append(el("span", "campo__rotulo", "Motivo (quebra, desgaste, calibração, bloqueio...) *"), motivo);

  const atualizarMotivo = () => { campoMotivo.hidden = select.value === "Disponível"; };
  select.addEventListener("change", atualizarMotivo);
  atualizarMotivo();

  const mensagem = el("p", "mensagem");
  mensagem.setAttribute("role", "alert");
  mensagem.hidden = true;

  const acoes = el("div", "edicao__acoes");
  const salvar = el("button", "botao", "Salvar status");
  salvar.type = "submit";
  const cancelar = el("button", "botao botao--secundario", "Cancelar");
  cancelar.type = "button";
  acoes.append(salvar, cancelar);

  formStatus.append(campoStatus, campoMotivo, mensagem, acoes);
  secao.append(botaoAbrir, formStatus);

  botaoAbrir.addEventListener("click", () => {
    botaoAbrir.hidden = true;
    formStatus.hidden = false;
    select.focus();
  });
  cancelar.addEventListener("click", () => {
    formStatus.reset();
    atualizarMotivo();
    mensagem.hidden = true;
    formStatus.hidden = true;
    botaoAbrir.hidden = false;
  });
  formStatus.addEventListener("submit", (evento) => {
    evento.preventDefault();
    salvarStatus(item.id, formStatus, mensagem, salvar);
  });

  return secao;
}

// Rota do UC04 (backend do Raphaell). Se ele usar outro caminho, troque só aqui.
const ROTA_DISPONIBILIDADE = (id) => `/api/itens/${encodeURIComponent(id)}/disponibilidade`;

async function salvarStatus(id, formStatus, mensagem, botaoSalvar) {
  const status = formStatus.elements.status_disponibilidade.value;
  const motivo = formStatus.elements.motivo_segregacao.value.trim();

  if (status !== "Disponível" && !motivo) {
    mostrarMensagem(mensagem, "Informe o motivo da indisponibilidade/segregação.", "erro");
    return;
  }

  const corpo = {
    usuario_id: PERFIS[perfilAtual()].usuario_id,
    status_disponibilidade: status,
    motivo_segregacao: status === "Disponível" ? null : motivo,
  };

  botaoSalvar.disabled = true;
  mostrarMensagem(mensagem, "Salvando...", "info");

  try {
    const resposta = await fetch(`${API_BASE}${ROTA_DISPONIBILIDADE(id)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(corpo),
    });
    const dados = await resposta.json().catch(() => ({}));

    if (!resposta.ok) {
      const detalhe = typeof dados.detail === "string" ? dados.detail : "";
      const textos = {
        400: `Dados inválidos. ${detalhe}`,
        403: "Sem permissão: apenas o Ferramenteiro pode alterar a disponibilidade.",
        404: "Item ou usuário não encontrado.",
        422: "Dados inválidos. Confira o status e o motivo.",
      };
      mostrarMensagem(mensagem, textos[resposta.status] || `Erro ao salvar (HTTP ${resposta.status}).`, "erro");
      return;
    }

    const novoStatus = dados.status_disponibilidade || status;
    await abrirFicha(id, `Status alterado para ${novoStatus}.`); // ficha com o estado novo
    buscar(campo.value);                                         // lista com o badge novo
  } catch (erro) {
    mostrarMensagem(mensagem, "Não foi possível conectar à API para salvar.", "erro");
    console.error(erro);
  } finally {
    botaoSalvar.disabled = false;
  }
}

/* ---------- Editar locação (UC02, só Ferramenteiro) ---------- */

function montarCampo(rotulo, nome, valor) {
  const label = el("label", "campo");
  const input = el("input", "campo__input");
  input.name = nome;
  input.value = valor || "";
  input.required = true;
  input.maxLength = 50;
  input.autocomplete = "off";
  label.append(el("span", "campo__rotulo", rotulo), input);
  return label;
}

function montarEdicaoLocacao(item) {
  const secao = el("section", "edicao so-ferramenteiro");
  const botaoEditar = el("button", "botao botao--secundario", "Editar locação");
  botaoEditar.type = "button";

  const formLocacao = el("form", "edicao__form");
  formLocacao.hidden = true;
  formLocacao.noValidate = true;

  const campos = el("div", "edicao__campos");
  campos.append(
    montarCampo("Armário", "armario", item.locacao?.armario),
    montarCampo("Gaveta", "gaveta", item.locacao?.gaveta),
    montarCampo("Posição", "posicao", item.locacao?.posicao),
  );

  const check = el("label", "edicao__check");
  const caixa = el("input");
  caixa.type = "checkbox";
  caixa.name = "registrar_divergencia";
  check.append(caixa, " Registrar resolução de divergência física (local encontrado diferente do cadastrado)");

  const mensagem = el("p", "mensagem");
  mensagem.setAttribute("role", "alert");
  mensagem.hidden = true;

  const acoes = el("div", "edicao__acoes");
  const salvar = el("button", "botao", "Salvar locação");
  salvar.type = "submit";
  const cancelar = el("button", "botao botao--secundario", "Cancelar");
  cancelar.type = "button";
  acoes.append(salvar, cancelar);

  formLocacao.append(campos, check, mensagem, acoes);
  secao.append(botaoEditar, formLocacao);

  botaoEditar.addEventListener("click", () => {
    botaoEditar.hidden = true;
    formLocacao.hidden = false;
    formLocacao.elements.armario.focus();
  });
  cancelar.addEventListener("click", () => {
    formLocacao.reset();
    mensagem.hidden = true;
    formLocacao.hidden = true;
    botaoEditar.hidden = false;
  });
  formLocacao.addEventListener("submit", (evento) => {
    evento.preventDefault();
    salvarLocacao(item.id, formLocacao, mensagem, salvar);
  });

  return secao;
}

function mostrarMensagem(alvo, texto, tipo) {
  alvo.textContent = texto;
  alvo.className = `mensagem mensagem--${tipo}`;
  alvo.hidden = false;
}

async function salvarLocacao(id, formLocacao, mensagem, botaoSalvar) {
  const f = formLocacao.elements;
  const locacao = {
    armario: f.armario.value.trim().toUpperCase(),
    gaveta: f.gaveta.value.trim().toUpperCase(),
    posicao: f.posicao.value.trim().toUpperCase(),
  };

  // UC03 3b / UC02 passo 4: os três campos são obrigatórios
  const vazios = Object.entries(locacao).filter(([, v]) => !v).map(([k]) => k);
  if (vazios.length) {
    mostrarMensagem(mensagem, `Preencha armário, gaveta e posição (faltando: ${vazios.join(", ")}).`, "erro");
    return;
  }

  const corpo = {
    usuario_id: PERFIS[perfilAtual()].usuario_id,
    locacao,
    registrar_divergencia: f.registrar_divergencia.checked,
  };

  botaoSalvar.disabled = true;
  mostrarMensagem(mensagem, "Salvando...", "info");

  try {
    const resposta = await fetch(`${API_BASE}/api/itens/${encodeURIComponent(id)}/locacao`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(corpo),
    });
    const dados = await resposta.json().catch(() => ({}));

    if (!resposta.ok) {
      const detalhe = typeof dados.detail === "string" ? dados.detail : "";
      const textos = {
        400: `Dados inválidos. ${detalhe}`,
        403: "Sem permissão: apenas o Ferramenteiro pode alterar a locação.",
        404: "Item ou usuário não encontrado.",
        422: "Dados inválidos. Confira armário, gaveta e posição.",
      };
      mostrarMensagem(mensagem, textos[resposta.status] || `Erro ao salvar (HTTP ${resposta.status}).`, "erro");
      return;
    }

    const novo = dados.item?.locacao?.endereco_formatado || `${locacao.armario}-${locacao.gaveta}-${locacao.posicao}`;
    let texto = `Locação atualizada para ${novo}.`;
    if (dados.divergencia_registrada) {
      texto += ` Divergência registrada (antes: ${dados.divergencia_registrada.valor_anterior || "—"}).`;
    }
    await abrirFicha(id, texto);   // recarrega a ficha com os dados novos
    buscar(campo.value);           // atualiza a lista de resultados
  } catch (erro) {
    mostrarMensagem(mensagem, "Não foi possível conectar à API para salvar.", "erro");
    console.error(erro);
  } finally {
    botaoSalvar.disabled = false;
  }
}

async function abrirFicha(id, mensagemSucesso) {
  if (!modal.open) {
    fichaConteudo.replaceChildren(el("p", "status", "Carregando ficha técnica..."));
    modal.showModal();
  }

  try {
    // Ficha e histórico são buscados ao mesmo tempo
    const [resposta, divergencias] = await Promise.all([
      fetch(`${API_BASE}/itens/${encodeURIComponent(id)}/ficha`),
      carregarDivergencias(id),
    ]);
    if (resposta.status === 404) throw new Error("Item não encontrado.");
    if (!resposta.ok) throw new Error(`HTTP ${resposta.status}`);
    const item = await resposta.json();
    const ficha = montarFicha(item);
    ficha.append(montarHistorico(divergencias));
    if (mensagemSucesso) {
      const aviso = el("p", "mensagem mensagem--ok", mensagemSucesso);
      aviso.setAttribute("role", "status");
      ficha.prepend(aviso);
    }
    fichaConteudo.replaceChildren(ficha);
    modal.scrollTop = 0;
  } catch (erro) {
    fichaConteudo.replaceChildren(el("p", "status status--erro", "Não foi possível carregar a ficha técnica."));
    console.error(erro);
  }
}

// Fecha ao clicar fora da caixa (no fundo escurecido)
modal.addEventListener("click", (evento) => {
  if (evento.target === modal) modal.close();
});

/* ---------- Cadastro de item (UC03, só Ferramenteiro) ---------- */

const modalCadastro = document.getElementById("modal-cadastro");
const formCadastro = document.getElementById("form-cadastro");
const mensagemCadastro = document.getElementById("cadastro-mensagem");

// Preenche as sugestões de OP e Estação com o que já existe no banco.
// Se falhar, o formulário continua funcionando (o campo aceita texto livre).
async function carregarSugestoes(rota, idLista, campoTexto) {
  try {
    const resposta = await fetch(`${API_BASE}${rota}`);
    if (!resposta.ok) throw new Error(`HTTP ${resposta.status}`);
    const dados = await resposta.json();
    document.getElementById(idLista).replaceChildren(
      ...dados.map((d) => { const o = el("option"); o.value = d[campoTexto]; return o; }),
    );
  } catch (erro) {
    console.error(erro);
  }
}

function abrirCadastro() {
  formCadastro.reset();
  mensagemCadastro.hidden = true;
  document.getElementById("campo-divergencia-obs").hidden = true;
  modalCadastro.showModal();
  modalCadastro.scrollTop = 0;
  formCadastro.elements.codigo_kardex.focus();
  carregarSugestoes("/api/ops", "lista-ops", "codigo_op");
  carregarSugestoes("/api/estacoes", "lista-estacoes", "nome");
}

// Campo de texto vazio vira null (o backend trata null como "não informado")
function textoOuNull(valor, maiusculo = false) {
  const limpo = (valor || "").trim();
  if (!limpo) return null;
  return maiusculo ? limpo.toUpperCase() : limpo;
}

function montarCorpoCadastro() {
  const f = formCadastro.elements;
  return {
    usuario_id: PERFIS[perfilAtual()].usuario_id,
    codigo_kardex: textoOuNull(f.codigo_kardex.value, true),
    numero: textoOuNull(f.numero.value, true),
    codigo_ve: textoOuNull(f.codigo_ve.value, true),
    medida_oring: textoOuNull(f.medida_oring.value),
    descricao: textoOuNull(f.descricao.value),
    tipo_item: f.tipo_item.value,
    quantidade_padrao: Number(f.quantidade_padrao.value),
    status_disponibilidade: f.status_disponibilidade.value,
    op: textoOuNull(f.op.value, true),
    estacao: textoOuNull(f.estacao.value),
    locacao: {
      armario: textoOuNull(f.armario.value, true),
      gaveta: textoOuNull(f.gaveta.value, true),
      posicao: textoOuNull(f.posicao.value, true),
    },
    ficha_tecnica: {
      especificacoes_medidas: textoOuNull(f.especificacoes_medidas.value),
      url_imagem_ilustrativa: textoOuNull(f.url_imagem_ilustrativa.value),
      observacoes_preparacao: textoOuNull(f.observacoes_preparacao.value),
    },
    divergencia: {
      registrar: f.divergencia_registrar.checked,
      observacao: f.divergencia_observacao.value.trim(),
    },
  };
}

// UC03 passo 4 e extensão 3b: obrigatórios antes de chamar a API
function validarCadastro(corpo) {
  const faltando = [];
  if (!corpo.codigo_kardex) faltando.push("Código Kardex");
  if (!corpo.descricao) faltando.push("Descrição");
  if (!corpo.locacao.armario) faltando.push("Armário");
  if (!corpo.locacao.gaveta) faltando.push("Gaveta");
  if (!corpo.locacao.posicao) faltando.push("Posição");
  return faltando;
}

async function enviarCadastro(evento) {
  evento.preventDefault();
  const corpo = montarCorpoCadastro();
  const botao = formCadastro.querySelector('button[type="submit"]');

  const faltando = validarCadastro(corpo);
  if (faltando.length) {
    mostrarMensagem(mensagemCadastro, `Preencha os campos obrigatórios: ${faltando.join(", ")}.`, "erro");
    return;
  }

  botao.disabled = true;
  mostrarMensagem(mensagemCadastro, "Cadastrando...", "info");

  try {
    const resposta = await fetch(`${API_BASE}/api/itens`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(corpo),
    });
    const dados = await resposta.json().catch(() => ({}));

    if (resposta.status !== 201) {
      const detalhe = typeof dados.detail === "string" ? dados.detail : "";
      const textos = {
        400: `Dados inválidos. ${detalhe}`,
        403: "Sem permissão: apenas o Ferramenteiro pode cadastrar itens.",
        404: "Usuário não encontrado.",
        409: `Já existe um item com o código Kardex ${corpo.codigo_kardex}.`,
        422: "Dados inválidos. Confira os campos do formulário.",
      };
      mostrarMensagem(mensagemCadastro, textos[resposta.status] || `Erro ao cadastrar (HTTP ${resposta.status}).`, "erro");
      return;
    }

    const item = dados.item;
    let texto = `Item ${item.codigo_kardex} cadastrado em ${item.locacao?.endereco_formatado || "locação informada"}.`;
    if (dados.divergencia_registrada) texto += " Divergência da conferência registrada.";

    // Fecha o cadastro, mostra o item novo na busca (UC03: disponível na hora) e abre a ficha dele
    modalCadastro.close();
    campo.value = item.codigo_kardex;
    buscar(campo.value);
    abrirFicha(item.id, texto);
  } catch (erro) {
    mostrarMensagem(mensagemCadastro, "Não foi possível conectar à API para cadastrar.", "erro");
    console.error(erro);
  } finally {
    botao.disabled = false;
  }
}

formCadastro.addEventListener("submit", enviarCadastro);

// Mostra o campo de observação só quando a divergência for marcada
formCadastro.elements.divergencia_registrar.addEventListener("change", (evento) => {
  document.getElementById("campo-divergencia-obs").hidden = !evento.target.checked;
});

document.getElementById("botao-novo-item").addEventListener("click", abrirCadastro);
document.getElementById("cadastro-cancelar").addEventListener("click", () => modalCadastro.close());
modalCadastro.addEventListener("click", (evento) => {
  if (evento.target === modalCadastro) modalCadastro.close();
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
  buscar(campo.value, { registrar: true }); // busca confirmada entra no histórico
});

// Clique em um item da lista abre a ficha técnica
lista.addEventListener("click", (evento) => {
  const botao = evento.target.closest(".item");
  if (botao) abrirFicha(botao.dataset.id);
});

// Favoritos e histórico são por usuário: recarrega ao trocar de perfil
seletorPerfil.addEventListener("change", () => {
  carregarFavoritos();
  carregarHistorico();
});

// Ao abrir a página, já mostra a lista completa, os favoritos e as buscas recentes
buscar("");
carregarFavoritos();
carregarHistorico();
