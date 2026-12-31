import { Mapa } from "/mapa-territorios.js";
import { markdown } from "/texto-markdown.js";

const $ = s => document.querySelector(s);
const tela = $("#tela");

const TIPOS = {
  task: "Tarefa", project: "Projeto", decision: "Decisão", source: "Fonte", approval: "Aprovação",
  automation: "Automação", document: "Documento", meeting: "Reunião", risk: "Risco", milestone: "Marco",
  deliverable: "Entrega", dependency: "Dependência", deadline: "Prazo", inbox: "Captura", tec: "Registro técnico",
  note: "Nota", person: "Pessoa", habit: "Hábito", run: "Execução", handoff: "Passagem", session: "Sessão", event: "Evento",
};
const GRUPOS = [
  ["atrasado", "Atrasado"], ["hoje", "Vence hoje"], ["aprovacao", "Esperando sua aprovação"], ["tarefa", "Tarefas"],
  ["habito", "Hábitos para hoje"],
  ["inbox", "Caixa de entrada"], ["decisao", "Decisões em aberto"], ["rascunho", "Notas em rascunho"],
];
const SITUACOES = {
  todo: "A fazer", backlog: "Na fila", ready: "Pronta para começar", in_progress: "Em andamento", blocked: "Bloqueada",
  review: "Em revisão", done: "Concluída", cancelled: "Cancelada", active: "Ativo", planned: "Planejado",
  proposed: "Proposta", approved: "Aprovada", rejected: "Rejeitada", pending: "Pendente", raw: "Por processar",
  archived: "Arquivado", decided: "Decidida", paused: "Em pausa", open: "Aberto", closed: "Encerrado", registered: "Registrada",
};
const MATURIDADE = { draft: "Rascunho", active: "Em desenvolvimento", canonical: "Consolidada", superseded: "Substituída" };
const ELOS = { cita: "Cita", projeto: "Faz parte de", fonte: "Tem como fonte", supersedes: "Substitui",
  contradicts: "Contradiz", causes: "Causa", fixes: "Resolve" };
const MODOS = {
  zen: ["Zen", "Só o próximo assunto e a captura"],
  minimal: ["Minimal", "O que está em aberto, em uma lista"],
  pro: ["Pro", "Tudo: filtros, mapa, detalhes e saúde do cérebro"],
};
const TEMAS = { sistema: "Igual ao computador", light: "Claro", dark: "Escuro" };

const guardado = (chave, validos, padrao) => {
  try { const v = localStorage.getItem(chave); return v in validos ? v : padrao; } catch { return padrao; }
};
const guardar = (chave, v) => { try { localStorage.setItem(chave, v); } catch { /* sem armazenamento: vale só agora */ } };

let modo = guardado("modo", MODOS, "minimal");
let tema = guardado("tema", TEMAS, "sistema");
let dados = null;
let porId = new Map();
const filtro = { q: "", area: null, tipo: "", situacao: "tudo" };
let achados = null;                 // Map id -> trecho, quando há busca
let mapa = null;
let numeroBusca = 0;
let numeroTela = 0;

// ------------------------------------------------------------------ apoio

function el(tag, props = {}, ...filhos) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "class") e.className = v;
    else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...filhos.flat().filter(f => f !== null && f !== undefined && f !== false));
  return e;
}
function icone(nome, classe = "") {
  const NS = "http://www.w3.org/2000/svg";
  const s = document.createElementNS(NS, "svg"), u = document.createElementNS(NS, "use");
  s.setAttribute("class", `icone ${classe}`); s.setAttribute("aria-hidden", "true");
  u.setAttribute("href", `#i-${nome}`); s.append(u);
  return s;
}
const botaoIcone = (nome, rotulo, onclick) =>
  el("button", { class: "redondo", type: "button", "aria-label": rotulo, title: rotulo, onclick }, icone(nome));

async function pedir(url, corpo) {
  let r;
  try {
    r = await fetch(url, corpo && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) });
  } catch {
    throw Object.assign(new Error("O painel foi encerrado. Rode cosmos panel de novo para voltar"), { desligado: true });
  }
  const d = await r.json();
  if (!r.ok) throw new Error(d.erro);
  return d;
}

const dia = iso => new Date(iso + "T12:00:00");
const distancia = iso => Math.round((dia(iso) - dia(dados.hoje)) / 86400000);
function quando(iso) {
  if (!iso) return "sem data";
  const d = distancia(iso);
  if (d === 0) return "hoje";
  if (Math.abs(d) < 30) return new Intl.RelativeTimeFormat("pt-BR", { numeric: "auto" }).format(d, "day");
  return dia(iso).toLocaleDateString("pt-BR", { day: "numeric", month: "short", year: "numeric" });
}
function rotuloDia(iso) {
  if (!iso) return "Sem data";
  const t = distancia(iso) > -7 ? quando(iso) : dia(iso).toLocaleDateString("pt-BR", { month: "long", year: "numeric" });
  return t[0].toUpperCase() + t.slice(1);
}
const nomeArea = slug => dados.areas.find(a => a.slug === slug)?.titulo ?? "";
const nomeAreas = it => it.areas.map(nomeArea).join(", ");
const areasEmUso = () => dados.areas.filter(a => !a.arquivada);
const aniversario = data => new Date(`2000-${data.slice(-5)}T12:00`).toLocaleDateString("pt-BR", { day: "numeric", month: "long" });
const resumo = it => !it.resumo ? "" : it.tipo === "habit"
  ? `${it.resumo.this_week} de ${it.resumo.times_per_week} nesta semana`
  : it.resumo.last_contact && `último registro ${quando(it.resumo.last_contact)}`;
const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;

function recado(texto, id) {
  const r = $("#recado");
  r.replaceChildren(icone("circle-check"), texto,
    ...(id ? [el("button", { class: "elo", type: "button", onclick: () => { r.replaceChildren(); ir(`item/${id}`); } }, "Abrir")] : []));
  clearTimeout(recado.t);
  recado.t = setTimeout(() => r.replaceChildren(), 6000);
}
function avisar(texto) { const a = $("#aviso"); a.hidden = !texto; a.textContent = texto ?? ""; }

// ------------------------------------------------------------- navegação

const rota = () => location.hash.replace(/^#\/?/, "").split("/");
const ir = destino => { location.hash = `/${destino}`; };
const largo = matchMedia("(min-width: 960px)");

function voltar() { history.state?.dentro ? history.back() : ir(""); }
addEventListener("hashchange", () => {
  history.replaceState({ dentro: true }, "");
  mostrar(true);
});

function topo(titulo, ...acoes) {
  return el("header", { class: "topo voltar" }, botaoIcone("arrow-left", "Voltar", voltar), el("h1", {}, titulo), ...acoes);
}

function mostrar(mudouTela = false) {
  if (!dados) return;
  const [nome, arg] = rota();
  numeroTela++;
  const rolagem = mudouTela ? 0 : tela.querySelector(".rolagem")?.scrollTop ?? 0;
  const noPainel = nome === "item" && modo === "pro" && largo.matches;
  const inicioPro = modo === "pro" && (!nome || noPainel);

  // No Pro, trocar de item não refaz a tela: o mapa e a lista ficam onde estão.
  if (inicioPro && tela.dataset.tela === "pro") { atualizarPro(noPainel ? arg : null, mudouTela); return; }
  mapa?.destruir(); mapa = null;
  tela.dataset.tela = inicioPro ? "pro" : nome || modo;
  if (modo !== "pro" && nome !== "mapa") Object.assign(filtro, { area: null, tipo: "", situacao: "tudo" });

  if (inicioPro) { telaPro(); atualizarPro(noPainel ? arg : null, false); }
  else if (nome === "item") telaItem(arg, rolagem);
  else if (nome === "mapa") telaMapa();
  else if (nome === "saude") telaSaude();
  else if (nome === "ajustes") telaAjustes();
  else if (modo === "zen") telaZen();
  else telaMinimal();
  const nova = tela.querySelector(".rolagem");
  if (nova) nova.scrollTop = rolagem;
  if (mudouTela) tela.focus({ preventScroll: true });
}

// ----------------------------------------------------------- lista e busca

const porOrdem = (a, b) => a.ordem - b.ordem || (a.prazo || "9") .localeCompare(b.prazo || "9") || b.atualizado.localeCompare(a.atualizado);
const abertos = () => dados.itens.filter(i => i.grupo);

function passa(it) {
  return (achados ? achados.has(it.id) : it.no_mapa || !!it.grupo)      // automações só pela busca
    && (filtro.area === null || (filtro.area ? it.areas.includes(filtro.area) : !it.area))
    && (!filtro.tipo || it.tipo === filtro.tipo)
    && (filtro.situacao === "tudo" || (filtro.situacao === "aberto" ? !!it.grupo : it.parado));
}

function linha(it, escolhido) {
  const partes = [TIPOS[it.tipo] ?? it.tipo, nomeAreas(it), resumo(it)];
  if (it.situacao === "blocked") partes.push("Bloqueada");
  if (it.arquivado) partes.push("Arquivado");
  if (it.local) partes.push("Só neste computador");
  const meta = el("span", { class: "meta" }, partes.filter(Boolean).join(" · "));
  if (it.prazo && it.grupo) meta.append(" · ", el("span", { class: it.grupo === "atrasado" && "atrasado" }, `vence ${quando(it.prazo)}`.replace(/^vence (há|ontem|anteontem)/, "venceu $1")));
  const trecho = achados?.get(it.id);
  return el("button", { class: "linha", type: "button", "data-id": it.id, "aria-current": escolhido === it.id && "true",
    onclick: () => ir(`item/${it.id}`) },
    el("span", { class: "titulo" }, it.titulo), meta, trecho && el("span", { class: "meta titulo" }, trecho));
}

function secoes(pares, escolhido) {
  const saida = [];
  let falta = 400;                // lista longa: a busca e os filtros encurtam
  let total = 0;
  for (const [titulo, itens] of pares) {
    total += itens.length;
    if (!itens.length || falta <= 0) continue;
    saida.push(el("h2", { class: "secao" }, titulo, el("span", {}, String(itens.length))),
      ...itens.slice(0, falta).map(i => linha(i, escolhido)));
    falta -= itens.length;
  }
  if (falta < 0) saida.push(el("p", { class: "vazio" }, `Mostrando 400 de ${total}. Use a busca ou os filtros para chegar ao resto`));
  return saida;
}

function resultados(itens, escolhido) {
  if (!itens.length) return [el("p", { class: "vazio" }, `Nada com “${filtro.q}”. A busca olha títulos e conteúdo; tente outra palavra`)];
  const ordem = [...achados.keys()];
  return secoes([["Encontrados", itens.sort((a, b) => ordem.indexOf(a.id) - ordem.indexOf(b.id))]], escolhido);
}

function campoBusca(aoMudar) {
  const limpar = botaoIcone("x", "Limpar a busca", () => { campo.value = ""; procurar(); campo.focus(); });
  let espera;
  const procurar = async () => {
    filtro.q = campo.value.trim();
    limpar.hidden = !filtro.q;
    const n = ++numeroBusca;
    try {
      const r = filtro.q ? await pedir(`/api/busca?q=${encodeURIComponent(filtro.q)}`) : null;
      if (n !== numeroBusca) return;          // chegou depois de outra mais nova
      achados = r && new Map(r.map(a => [a.id, a.trecho]));
      aoMudar();
    } catch (e) { avisar(e.message); }
  };
  const campo = el("input", { type: "search", id: "busca", placeholder: "Buscar em tudo", "aria-label": "Buscar em títulos e conteúdo",
    autocomplete: "off", oninput: () => { clearTimeout(espera); espera = setTimeout(procurar, 150); },
    onkeydown: e => { if (e.key === "Escape" && campo.value) { campo.value = ""; procurar(); } } });
  campo.value = filtro.q;
  limpar.hidden = !filtro.q;
  return el("div", { class: "busca" }, icone("search"), campo, limpar);
}

function limparBusca() {
  const campo = $("#busca");
  filtro.q = ""; achados = null; numeroBusca++;
  if (campo?.value) { campo.value = ""; campo.dispatchEvent(new Event("input")); }
}

const base = () => el("footer", { class: "base" }, el("div", { class: "coluna" },
  el("button", { class: "secundario", type: "button", onclick: () => ir("mapa") }, "Mapa"),
  el("button", { class: "primario", type: "button", onclick: abrirCaptura }, "Capturar")));

const cerebroVazio = () => el("p", { class: "vazio" }, dados.itens.length
  ? "Nada em aberto. O que você capturar aparece aqui"
  : "Este cérebro ainda não tem conteúdo. Capture a primeira ideia para começar");

// ------------------------------------------------------------------ telas

function telaZen() {
  const ab = abertos();
  const grupo = GRUPOS.find(([g]) => ab.some(i => i.grupo === g));
  let foco;
  if (!grupo) foco = el("div", { class: "foco" }, el("p", { class: "grande" }, "Nada em aberto"), el("p", { class: "meta" }, "O que você capturar aparece aqui"));
  else {
    const it = ab.filter(i => i.grupo === grupo[0]).sort(porOrdem)[0];
    const motivo = grupo[0] === "atrasado" ? `Venceu ${quando(it.prazo)}` : { inbox: "Na caixa de entrada", tarefa: "Próxima tarefa", decisao: "Decisão em aberto", rascunho: "Nota em rascunho" }[grupo[0]] ?? grupo[1];
    foco = el("button", { class: "foco", type: "button", onclick: () => ir(`item/${it.id}`) },
      el("span", { class: `meta ${grupo[0] === "atrasado" ? "atrasado" : ""}` }, motivo),
      el("span", { class: "grande" }, it.titulo), it.area && el("span", { class: "meta" }, nomeAreas(it)));
  }
  tela.replaceChildren(
    el("header", { class: "topo" }, el("h1", { "aria-label": "Cosmos" }), botaoIcone("settings", "Ajustes", () => ir("ajustes"))),
    el("div", { class: "zen" }, foco),
    el("footer", { class: "base-zen" }, el("div", { class: "coluna" },
      el("button", { class: "discreto", type: "button", onclick: () => ir("lista") }, ab.length ? `Ver tudo em aberto (${ab.length})` : "Buscar no cérebro"),
      el("button", { class: "primario", type: "button", onclick: abrirCaptura }, "Capturar"))));
}

// Tarefa sem prazo vencido nem para hoje: a semana primeiro, e uma lista só não fica longa demais.
function secoesAbertas(ab) {
  const semana = i => i.prazo && distancia(i.prazo) <= 7;
  return GRUPOS.flatMap(([g, t]) => {
    const itens = ab.filter(i => i.grupo === g);
    if (g !== "tarefa") return [[t, itens]];
    return [["Tarefas dos próximos 7 dias", itens.filter(semana)],
      ["Tarefas para depois", itens.filter(i => i.prazo && !semana(i)).sort((a, b) => a.prazo.localeCompare(b.prazo))],
      ["Tarefas sem prazo", itens.filter(i => !i.prazo)]];
  });
}

function telaMinimal() {
  const lista = el("div", { class: "coluna" });
  const preencher = () => {
    const ab = abertos().sort(porOrdem);
    lista.replaceChildren(...(achados ? resultados(dados.itens.filter(passa))
      : ab.length ? secoes(secoesAbertas(ab)) : [cerebroVazio()]));
  };
  const cabeca = rota()[0] === "lista" && modo === "zen" ? topo("Em aberto")
    : el("header", { class: "topo" }, el("h1", {}, "Cosmos"), botaoIcone("settings", "Ajustes", () => ir("ajustes")));
  tela.replaceChildren(cabeca, el("div", { class: "rolagem" }, el("div", { class: "coluna" }, campoBusca(preencher)), lista), base());
  preencher();
}

function filtros(aoMudar) {
  const caixa = el("div", { class: "filtros" });
  const chips = el("div", { class: "chips", role: "group", "aria-label": "Filtros" });
  const chip = (texto, ativo, acao) => el("button", { class: "chip", type: "button", "aria-pressed": String(ativo),
    onclick: () => { acao(); montar(); aoMudar(); } }, texto);
  const montar = () => {
    const x = chips.scrollLeft;
    const tipos = [...new Set(dados.itens.filter(i => i.no_mapa).map(i => i.tipo))].sort((a, b) => (TIPOS[a] ?? a).localeCompare(TIPOS[b] ?? b));
    const seletor = el("select", { class: "chip", "aria-label": "Tipo", onchange: () => { filtro.tipo = seletor.value; aoMudar(); } },
      el("option", { value: "" }, "Todos os tipos"), ...tipos.map(t => el("option", { value: t }, TIPOS[t] ?? t)));
    seletor.value = filtro.tipo;
    const semArea = dados.itens.some(i => i.no_mapa && !i.area);
    chips.replaceChildren(
      ...[["tudo", "Tudo"], ["aberto", "Em aberto"], ["parado", `Parado há ${dados.dias_parado} dias`]]
        .map(([v, t]) => chip(t, filtro.situacao === v, () => { filtro.situacao = v; })),
      seletor, el("span", { class: "divisa" }),
      ...areasEmUso().map(a => chip(a.titulo, filtro.area === a.slug, () => { filtro.area = filtro.area === a.slug ? null : a.slug; })),
      ...(semArea && areasEmUso().length ? [chip("Sem área", filtro.area === "", () => { filtro.area = filtro.area === "" ? null : ""; })] : []));
    chips.scrollLeft = x;
  };
  montar();
  caixa.append(campoBusca(aoMudar), chips);
  caixa.refazer = montar;
  return caixa;
}

function caixaMapa(aoMudar) {
  const caixa = el("div", { class: "mapa" },
    el("p", { class: "legenda" }, `Destacado: em aberto. Apagado: parado há ${dados.dias_parado} dias ou arquivado. Maior: mais ligado`),
    el("div", { class: "controles" }, botaoIcone("plus", "Aproximar", () => mapa.zoom(1.4)),
      botaoIcone("minus", "Afastar", () => mapa.zoom(1 / 1.4)), botaoIcone("maximize", "Mostrar tudo", () => mapa.enquadrar())));
  mapa = new Mapa(caixa, {
    aoEscolher: id => ir(`item/${id}`),
    aoFiltrarArea: slug => { filtro.area = filtro.area === slug ? null : slug; aoMudar(); },
  });
  mapa.dados(dados.itens.filter(i => i.no_mapa), dados.ligacoes,
    dados.areas.filter(a => !a.arquivada || dados.itens.some(i => i.area === a.slug)));
  return caixa;
}

let pro = null;
function telaPro() {
  const mudou = () => atualizarPro(rota()[0] === "item" ? rota()[1] : null, false);
  const f = filtros(mudou);
  pro = { f, lista: el("div"), rolagem: null, painel: el("aside", { class: "painel", "aria-label": "Detalhes" }), item: null };
  pro.rolagem = el("div", { class: "rolagem" }, pro.lista);
  pro.corpo = el("div", { class: "pro" }, pro.rolagem, caixaMapa(mudou), pro.painel);
  tela.replaceChildren(
    el("header", { class: "topo" }, el("h1", {}, "Cosmos"), botaoIcone("activity", "Saúde do cérebro", () => ir("saude")),
      botaoIcone("settings", "Ajustes", () => ir("ajustes"))),
    f, pro.corpo, base());
}

function atualizarPro(id, focar) {
  pro.f.refazer();
  const itens = dados.itens.filter(passa);
  let conteudo;
  if (achados) conteudo = resultados(itens, id);
  else if (!dados.itens.length) conteudo = [cerebroVazio()];
  else if (!itens.length) conteudo = [el("p", { class: "vazio" }, "Nenhum item com estes filtros")];
  else {
    const dias = new Map();
    for (const it of itens.sort((a, b) => b.atualizado.localeCompare(a.atualizado))) {
      const r = rotuloDia(it.dia);
      dias.has(r) ? dias.get(r).push(it) : dias.set(r, [it]);
    }
    conteudo = secoes([...dias], id);
  }
  const onde = pro.rolagem.scrollTop;
  pro.lista.replaceChildren(...conteudo);
  pro.rolagem.scrollTop = onde;
  mapa.mostrar({ passa, escolhido: id });
  pro.corpo.classList.toggle("com-item", !!id);
  pro.painel.hidden = !id;
  if (pro.item !== id) { pro.item = id; pro.painel.scrollTop = 0; }
  if (id) carregarItem(id, pro.painel, botaoIcone("x", "Fechar detalhes", () => ir("")), focar);
  else pro.painel.replaceChildren();
}

function telaMapa() {
  const mudou = () => { f.refazer(); mapa.mostrar({ passa, escolhido: null }); };
  const f = filtros(mudou);
  const temMapa = dados.itens.some(i => i.no_mapa);
  tela.replaceChildren(topo("Mapa"), f, temMapa ? caixaMapa(mudou) : cerebroVazio());
  if (temMapa) mapa.mostrar({ passa, escolhido: null });
}

function telaItem(id, rolagem) {
  const lugar = el("div", { class: "coluna" });
  tela.replaceChildren(topo(TIPOS[porId.get(id)?.tipo] ?? "Item"), el("div", { class: "rolagem" }, lugar));
  carregarItem(id, lugar, null, false).then(() => { lugar.parentElement.scrollTop = rolagem; });
}

async function carregarItem(id, lugar, fechar, focar) {
  const n = ++numeroTela;
  let it;
  try { it = await pedir(`/api/item?id=${encodeURIComponent(id)}`); } catch (e) {
    if (n === numeroTela) lugar.replaceChildren(el("p", { class: "vazio" }, e.message));
    return;
  }
  if (n !== numeroTela) return;
  const elo = (alvo, rotulo) => porId.has(alvo)
    ? el("button", { class: "elo", type: "button", onclick: () => ir(`item/${alvo}`) }, rotulo || porId.get(alvo).titulo)
    : el("span", { class: "meta" }, `${rotulo || alvo} (não encontrado)`);
  const ficha = [
    ["Situação", (SITUACOES[it.situacao] ?? it.situacao) + (it.motivo_bloqueio ? `: ${it.motivo_bloqueio}` : "")],
    ["Prazo", it.prazo && quando(it.prazo)], ["Área", nomeAreas(it)], ["Registros", resumo(it)],
    ["Quem é", it.resumo?.relationship], ["Aniversário", it.resumo?.birthday && aniversario(it.resumo.birthday)],
    ["Maturidade", it.tipo === "note" && (MATURIDADE[it.autoridade] ?? it.autoridade)],
    ["Atualizado", quando(it.dia)], ["Arquivo", it.caminho],
  ].filter(([, v]) => v);
  const saem = dados.ligacoes.filter(l => l.de === id), chegam = dados.ligacoes.filter(l => l.para === id);
  const bloco = (titulo, alvos) => alvos.length > 0 && el("section", {}, el("h3", {}, titulo), ...alvos.map(a => linha(porId.get(a))));
  const porTipo = Map.groupBy ? Map.groupBy(saem, l => ELOS[l.tipo] ?? "Ligado a")
    : saem.reduce((m, l) => { const k = ELOS[l.tipo] ?? "Ligado a"; m.set(k, [...(m.get(k) ?? []), l]); return m; }, new Map());
  const titulo = el("h1", { tabindex: "-1" }, it.titulo);
  const repetido = it.corpo.trim() === it.titulo;
  lugar.replaceChildren(el("article", { class: "item" },
    el("div", { class: "cabeca" }, el("div", {}, fechar && el("p", { class: "meta" }, TIPOS[it.tipo] ?? it.tipo), titulo), fechar),
    el("dl", { class: "ficha" }, ...ficha.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)])),
    !repetido && it.corpo.trim() && markdown(it.corpo, elo),
    el("div", { class: "acoes" }, el("button", { class: "secundario", type: "button", onclick: async () => {
      try { await pedir("/api/abrir", { id }); recado("Arquivo aberto no seu editor"); } catch (e) { avisar(e.message); }
    } }, icone("external-link"), "Abrir arquivo")),
    ...[...porTipo].map(([t, ls]) => bloco(t, ls.map(l => l.para))),
    bloco("Citado por", chegam.map(l => l.de)),
    !saem.length && !chegam.length && it.no_mapa && el("p", { class: "meta" }, "Ainda sem ligação com outros itens")));
  if (focar) titulo.focus({ preventScroll: true });
}

async function telaSaude() {
  const lugar = el("div", { class: "coluna" }, el("p", { class: "vazio" }, "Verificando"));
  tela.replaceChildren(topo("Saúde do cérebro"), el("div", { class: "rolagem" }, lugar));
  const n = numeroTela;
  let s;
  try { s = await pedir("/api/saude"); } catch (e) { lugar.replaceChildren(el("p", { class: "vazio" }, e.message)); return; }
  if (n !== numeroTela) return;
  const NOMES = { ok: "Em ordem", atencao: "Atenção", problema: "Problema" };
  const verifica = v => el("div", { class: "verifica" }, icone(v.estado === "ok" ? "circle-check" : "triangle-alert", v.estado),
    el("div", {}, el("h2", {}, v.titulo), el("p", { class: "meta" }, `${NOMES[v.estado]}: ${v.detalhe}`),
      (v.itens?.length || v.linhas?.length) > 0 && el("details", {}, el("summary", {}, "Ver quais"),
        ...[...new Set(v.itens)].map(i => linha(porId.get(i))).filter(Boolean), ...v.linhas.map(l => el("p", { class: "meta" }, l)))));
  const todas = [...s.verificacoes, ...s.sistema], certas = todas.filter(v => v.estado === "ok").length;
  lugar.replaceChildren(
    el("p", { class: "placar" }, el("strong", {}, `${certas} de ${todas.length}`), el("span", { class: "meta" }, "verificações em ordem")),
    el("div", { class: "cartao" }, ...s.verificacoes.map(verifica)),
    ...(s.areas.length ? [el("h2", { class: "secao" }, "Áreas da vida"), el("div", { class: "cartao rolagem-x" }, el("table", {},
      el("thead", {}, el("tr", {}, ...["Área", "Itens", "Em aberto", "Atrasados", "Último movimento"].map(t => el("th", { scope: "col" }, t)))),
      el("tbody", {}, ...s.areas.map(a => el("tr", {}, el("td", {}, a.titulo), el("td", {}, String(a.itens)), el("td", {}, String(a.abertos)),
        el("td", { class: a.atrasados > 0 && "atrasado" }, String(a.atrasados)), el("td", {}, a.ultimo ? quando(a.ultimo) : "nenhum"))))))] : []),
    ...(s.sugestoes.length ? [el("h2", { class: "secao" }, "Talvez falem da mesma coisa"), el("div", { class: "cartao" },
      ...s.sugestoes.map(g => el("div", { class: "verifica" }, el("div", {},
        linha(porId.get(g.de)), linha(porId.get(g.para)), el("p", { class: "meta" }, `Em comum: ${g.termos.join(", ")}`)))))] : []),
    el("h2", { class: "secao" }, "Sistema"), el("div", { class: "cartao" }, ...s.sistema.map(verifica)));
}

function telaAjustes() {
  const escolha = (nome, opcoes, atual, aoMudar) => el("div", { class: "cartao", role: "radiogroup", "aria-label": nome },
    ...Object.entries(opcoes).map(([v, t]) => el("label", { class: "opcao" },
      el("input", { type: "radio", name: nome, value: v, checked: v === atual, onchange: () => aoMudar(v) }),
      Array.isArray(t) ? el("span", {}, t[0], el("br"), el("span", { class: "meta" }, t[1])) : t)));
  tela.replaceChildren(topo("Ajustes"), el("div", { class: "rolagem" }, el("div", { class: "coluna" },
    el("h2", { class: "secao" }, "Modo"), escolha("Modo", MODOS, modo, v => {
      modo = v; guardar("modo", v);
      if (v !== "pro") Object.assign(filtro, { area: null, tipo: "", situacao: "tudo" });
      if (v === "zen") { filtro.q = ""; achados = null; }
    }),
    el("h2", { class: "secao" }, "Aparência"), escolha("Aparência", TEMAS, tema, v => { tema = v; guardar("tema", v); aplicarTema(); }),
    el("h2", { class: "secao" }, "Este cérebro"), el("div", { class: "cartao" },
      el("div", { class: "verifica" }, el("div", {}, el("h2", {}, dados.cerebro),
        el("p", { class: "meta" }, `${plural(dados.itens.length, "item", "itens")}, ${plural(dados.ligacoes.length, "ligação", "ligações")} e ${plural(areasEmUso().length, "área", "áreas")}. O painel só lê; a captura é a única gravação`))),
      el("button", { class: "discreto", type: "button", onclick: () => ir("saude") }, "Ver a saúde do cérebro")))));
}

// ---------------------------------------------------------------- captura

const janela = $("#captura"), texto = $("#captura-texto"), erroCaptura = $("#captura-erro"), salvar = $("#captura-guardar");
let gravando = false;
function abrirCaptura() { erroCaptura.hidden = true; if (!janela.open) janela.showModal(); texto.focus(); }
async function gravar() {
  if (gravando) return;
  const t = texto.value.trim();
  erroCaptura.hidden = true;
  if (!t) { erroCaptura.textContent = "Escreva algo para capturar"; erroCaptura.hidden = false; texto.focus(); return; }
  gravando = true; salvar.textContent = "Guardando";
  try {
    const { id } = await pedir("/api/captura", { texto: t });
    texto.value = ""; janela.close();
    limparBusca();                  // senão a captura nova ficaria fora da lista
    await atualizar();
    recado("Guardado na caixa de entrada", id);
  } catch (e) {                     // o texto continua no campo
    erroCaptura.textContent = `Não foi guardado: ${e.message}`; erroCaptura.hidden = false;
  } finally { gravando = false; salvar.textContent = "Guardar"; }
}
salvar.addEventListener("click", gravar);
$("#captura-cancelar").addEventListener("click", () => janela.close());
texto.addEventListener("keydown", e => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); gravar(); } });

// ------------------------------------------------------- tema e atualização

const escuro = matchMedia("(prefers-color-scheme: dark)");
function aplicarTema() {
  document.documentElement.dataset.mode = tema === "sistema" ? (escuro.matches ? "dark" : "light") : tema;
  mapa?.desenhar();
}
escuro.addEventListener("change", aplicarTema);
largo.addEventListener("change", () => { delete tela.dataset.tela; mostrar(); });

async function atualizar() {
  try {
    const d = await pedir(`/api/estado?versao=${dados?.versao ?? ""}`);
    avisar(null);
    if (d.igual) return;
    if (filtro.q) {
      const r = await pedir(`/api/busca?q=${encodeURIComponent(filtro.q)}`);
      achados = new Map(r.map(a => [a.id, a.trecho]));
    }
    dados = d;
    porId = new Map(d.itens.map(i => [i.id, i]));
    // Não refaz a tela embaixo de quem está digitando a busca: só os dados dela.
    if (tela.dataset.tela === "pro" && modo === "pro") mapa.dados(d.itens.filter(i => i.no_mapa), d.ligacoes, d.areas);
    const digitando = document.activeElement?.id === "busca", cursor = document.activeElement?.selectionStart;
    if (rota()[0] !== "ajustes" && rota()[0] !== "saude" || !tela.dataset.tela) mostrar();
    if (digitando && document.activeElement?.id !== "busca") { $("#busca")?.focus(); $("#busca")?.setSelectionRange(cursor, cursor); }
  } catch (e) {
    avisar(e.message);
    if (!dados) tela.replaceChildren(el("p", { class: "vazio" }, "Não foi possível ler o cérebro. A página tenta de novo sozinha"));
  }
}

addEventListener("keydown", e => {
  if (e.ctrlKey || e.metaKey || e.altKey || janela.open || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
  if (e.key === "/" && $("#busca")) { e.preventDefault(); $("#busca").focus(); }
  else if (e.key === "c") { e.preventDefault(); abrirCaptura(); }
  else if (e.key === "m") ir("mapa");
  else if (e.key === "Escape" && rota()[0]) tela.dataset.tela === "pro" ? ir("") : voltar();
});

aplicarTema();
(async function ciclo() {
  if (!document.hidden || !dados) await atualizar();
  setTimeout(ciclo, 4000);
})();
document.addEventListener("visibilitychange", () => { if (!document.hidden) atualizar(); });
