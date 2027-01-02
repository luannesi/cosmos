import { Mapa, URGENTE } from "/mapa-disco.js";
import { markdown } from "/texto-markdown.js";

const $ = s => document.querySelector(s);
const tela = $("#tela");

const TIPOS = {
  task: "Tarefa", project: "Projeto", decision: "Decisão", source: "Fonte", approval: "Aprovação",
  automation: "Automação", document: "Documento", meeting: "Reunião", risk: "Risco", milestone: "Marco",
  deliverable: "Entrega", dependency: "Dependência", deadline: "Prazo", inbox: "Captura", tec: "Registro técnico",
  note: "Nota", person: "Pessoa", habit: "Hábito", run: "Rotina", handoff: "Passagem", session: "Sessão", event: "Evento", review: "Revisão",
};
const GRUPOS = [
  ["atrasado", "Atrasado"], ["hoje", "Vence hoje"], ["aprovacao", "Esperando sua aprovação"], ["proposta", "Propostas das rotinas"], ["tarefa", "Tarefas"],
  ["habito", "Hábitos para hoje"],
  ["inbox", "Caixa de entrada"], ["decisao", "Decisões em aberto"], ["rascunho", "Notas em rascunho"],
];
const SITUACOES = {
  todo: "A fazer", backlog: "Na fila", ready: "Pronta para começar", in_progress: "Em andamento", blocked: "Bloqueada",
  review: "Em revisão", done: "Concluída", cancelled: "Cancelada", active: "Ativo", planned: "Planejado",
  proposed: "Proposta", approved: "Aprovada", rejected: "Rejeitada", pending: "Pendente", raw: "Por processar",
  archived: "Arquivado", decided: "Decidida", paused: "Em pausa", open: "Aberto", closed: "Encerrado", registered: "Registrada",
  running: "Rodando", completed: "Terminou", failed: "Não terminou", abandoned: "Interrompida", claimed: "Reservada", reset: "Recomeçada",
  awaiting_approval: "Esperando aprovação", idea: "Ideia", resolved: "Resolvida", mitigating: "Sendo tratado", materialized: "Aconteceu",
  delivered: "Entregue", accepted: "Aceita", analyzed: "Analisada", superseded: "Substituída", verified: "Verificada", expired: "Vencida",
  candidate: "Candidata", consolidated: "Consolidada", canonical: "Consolidada",
};
const MATURIDADE = { draft: "Rascunho", active: "Em desenvolvimento", canonical: "Consolidada", superseded: "Substituída" };
const ELOS = { cita: "Cita", projeto: "Faz parte de", fonte: "Tem como fonte", foco: "Foco da semana", supersedes: "Substitui",
  contradicts: "Contradiz", causes: "Causa", fixes: "Resolve" };
const MODOS = {
  zen: ["Zen", "Só o próximo assunto e a captura"],
  minimal: ["Minimal", "O que está em aberto, em uma lista"],
  pro: ["Pro", "Tudo: filtros, mapa, detalhes e cockpit"],
};
const REPETE = { "": "Não repete", daily: "Todo dia", weekdays: "Dias úteis", weekly: "Toda semana", biweekly: "A cada duas semanas",
  monthly: "Todo mês", quarterly: "A cada três meses", yearly: "Todo ano" };
const TEMAS = { sistema: "Igual ao aparelho", light: "Claro", dark: "Escuro" };

const guardado = (chave, validos, padrao) => {
  try { const v = localStorage.getItem(chave); return v in validos ? v : padrao; } catch { return padrao; }
};
const guardar = (chave, v) => { try { localStorage.setItem(chave, v); } catch { /* sem armazenamento: vale só agora */ } };

let modo = guardado("modo", MODOS, "minimal");
let tema = guardado("tema", TEMAS, "sistema");
let dados = null;
let copia = null;                   // o que ainda não saiu deste computador
let porId = new Map();
const filtro = { q: "", area: null, tipo: "", situacao: "tudo", periodo: "" };
let entendido = [];                 // palavra escrita -> a parecida que existe no cérebro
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
function desenho(tag, props = {}, ...filhos) {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(props)) k.startsWith("on") ? e.addEventListener(k.slice(2), v) : e.setAttribute(k, v);
  e.append(...filhos);
  return e;
}
// A mesma forma e a mesma cor do item no mapa: a situação nunca depende só da cor.
function marca(it) {
  const nome = it.grupo === "atrasado" ? "atrasado" : URGENTE.includes(it.grupo) ? "hoje"
    : it.tipo === "project" ? "projeto" : it.tipo === "person" ? "pessoa" : it.grupo ? "aberto" : "quieto";
  return simbolo(nome, it.grupo ? "aberta" : "");
}
const simbolo = (nome, classe = "") => icone(`marca-${nome}`, `marca ${nome} ${classe}`);
const botaoIcone = (nome, rotulo, onclick) =>
  el("button", { class: "redondo", type: "button", "aria-label": rotulo, title: rotulo, onclick }, icone(nome));

async function pedir(url, corpo) {
  let r;
  try {
    r = await fetch(url, corpo && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) });
  } catch {
    throw Object.assign(new Error(dados?.celular ? "O computador não respondeu. Veja se o painel está aberto nele" : "O painel foi encerrado. Rode cosmos panel de novo para voltar"), { desligado: true });
  }
  if (r.status === 401) { location.replace("/"); await new Promise(() => {}); }     // o acesso deste aparelho foi retirado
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
function etiquetaPrazo(it) {
  if (!it.prazo || !it.grupo) return null;
  const d = distancia(it.prazo);
  const curto = d < 30 ? quando(it.prazo) : dia(it.prazo).toLocaleDateString("pt-BR", { day: "numeric", month: "short", ...(d > 300 && { year: "numeric" }) });
  return el("span", { class: `etiqueta ${d < 0 ? "atrasado" : d === 0 ? "hoje" : ""}`, title: d < 0 ? "Prazo vencido" : "Prazo" },
    el("span", { class: "so-leitor" }, d < 0 ? "Venceu " : "Vence "), curto);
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

function recado(texto, id, voltarAtras, rotulo = "Desfazer", falha = false) {
  const r = $("#recado");
  r.className = falha ? "falha" : "";
  r.replaceChildren(icone(falha ? "triangle-alert" : "circle-check"), el("span", {}, texto),
    ...(id ? [el("button", { class: "elo", type: "button", onclick: () => { r.replaceChildren(); ir(`item/${id}`); } }, "Abrir")] : []),
    ...(voltarAtras ? [el("button", { class: "elo", type: "button", onclick: () => { r.replaceChildren(); voltarAtras(); } }, rotulo)] : []));
  if (!id && !voltarAtras) r.append(el("span"));
  clearTimeout(recado.t);
  recado.t = setTimeout(() => r.replaceChildren(), voltarAtras ? 10000 : 5000);
}
function avisar(texto) { const a = $("#aviso"); a.hidden = !texto; a.textContent = texto ?? ""; }

// ------------------------------------------------------------- navegação

const rota = () => location.hash.replace(/^#\/?/, "").split("/");
const ir = destino => { location.hash = `/${destino}`; };
const largo = matchMedia("(min-width: 960px)");

function voltar() { history.state?.dentro ? history.back() : ir(""); }
addEventListener("hashchange", () => {
  history.replaceState({ dentro: true }, "");
  if (rota()[0] !== "triagem") { conta = {}; pulados.clear(); atualTriagem = null; }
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
  const mesma = !mudouTela && tela.dataset.tela === nome;
  mapa?.destruir(); mapa = null;
  tela.dataset.tela = inicioPro ? "pro" : nome || modo;
  if (modo !== "pro" && nome !== "mapa" && nome !== "item") semFiltros();

  if (inicioPro) { telaPro(); atualizarPro(noPainel ? arg : null, false); }
  else if (nome === "item") telaItem(arg, rolagem);
  else if (nome === "mapa") telaMapa();
  else if (nome === "saude") telaSaude(mesma);
  else if (nome === "ajustes") telaAjustes();
  else if (nome === "triagem") telaTriagem();
  else if (modo === "zen") telaZen();
  else telaMinimal();
  const nova = tela.querySelector(".rolagem");
  if (nova) nova.scrollTop = rolagem;
  if (mudouTela) tela.focus({ preventScroll: true });
}

// ----------------------------------------------------------- lista e busca

function guardarAchados(r) {
  achados = r && new Map(r.itens.map(a => [a.id, a.trecho]));
  entendido = r ? Object.entries(r.entendido) : [];
}
const semFiltros = () => Object.assign(filtro, { area: null, tipo: "", situacao: "tudo", periodo: "" });
const porOrdem = (a, b) => a.ordem - b.ordem || (a.prazo || "9") .localeCompare(b.prazo || "9") || b.atualizado.localeCompare(a.atualizado);
const abertos = () => dados.itens.filter(i => i.grupo);
const paraHoje = () => URGENTE.flatMap(g => dados.itens.filter(i => i.grupo === g).sort(porOrdem));

// O último movimento, contado em dias até hoje.
const PERIODOS = [["7", "Últimos 7 dias"], ["30", "Últimos 30 dias"], ["90", "Últimos 90 dias"], ["365", "Último ano"]];
const noPeriodo = it => it.dia && Date.parse(dados.hoje) - Date.parse(it.dia) < +filtro.periodo * 86400000;

function passa(it) {
  return (achados ? achados.has(it.id) : it.no_mapa || !!it.grupo)      // automações só pela busca
    && (filtro.area === null || (filtro.area ? it.areas.includes(filtro.area) : !it.area))
    && (!filtro.tipo || it.tipo === filtro.tipo)
    && (!filtro.periodo || noPeriodo(it))
    && (filtro.situacao === "tudo" || (filtro.situacao === "hoje" ? URGENTE.includes(it.grupo)
      : filtro.situacao === "aberto" ? !!it.grupo : it.parado));
}

function linha(it, escolhido) {
  const partes = [TIPOS[it.tipo] ?? it.tipo, nomeAreas(it), resumo(it)];
  if (it.situacao === "blocked") partes.push("Bloqueada");
  if (it.repete && it.grupo) partes.push(REPETE[it.repete] ?? it.repete);
  if (it.arquivado) partes.push("Arquivado");
  if (it.local) partes.push("Só neste computador");
  const trecho = achados?.get(it.id);
  const faz = it.tipo === "task" || it.tipo === "habit";
  return el("div", { class: "linha", "data-id": it.id, "aria-current": escolhido === it.id && "true" },
    faz ? botaoFazer(it) : marca(it),
    el("button", { class: "abrir", type: "button", onclick: () => ir(`item/${it.id}`) },
      el("span", { class: "texto" }, el("span", { class: "titulo" }, it.titulo),
        el("span", { class: "meta" }, partes.filter(Boolean).join(" · ")), trecho && el("span", { class: "meta titulo" }, trecho)),
      etiquetaPrazo(it)));
}

function secoes(pares, escolhido) {
  const saida = [];
  let falta = 400;                // lista longa: a busca e os filtros encurtam
  let total = 0;
  for (const [titulo, itens] of pares) {
    total += itens.length;
    if (!itens.length || falta <= 0) continue;
    const curta = !achados && itens.length > 7 && !secaoAberta.has(titulo), visiveis = curta ? itens.slice(0, 5) : itens.slice(0, falta);
    if (escolhido && curta && itens.some(i => i.id === escolhido) && !visiveis.some(i => i.id === escolhido)) visiveis.push(itens.find(i => i.id === escolhido));
    saida.push(el("section", { class: "grupo" }, el("h2", { class: "secao" }, titulo, el("span", {}, String(itens.length)),
        titulo === "Caixa de entrada" && el("button", { class: "elo", type: "button", onclick: () => ir("triagem") }, "Fazer triagem")),
      ...visiveis.map(i => linha(i, escolhido)),
      curta && el("button", { class: "mais", type: "button", onclick: () => { secaoAberta.add(titulo); mostrar(); } }, `Ver mais ${itens.length - visiveis.length}`)));
    falta -= visiveis.length;
  }
  if (falta < 0) saida.push(el("p", { class: "vazio" }, `Mostrando 400 de ${total}. Use a busca ou os filtros para chegar ao resto`));
  return saida;
}

const nadaAqui = texto => el("div", { class: "vazio" }, el("p", {}, texto),
  el("button", { class: "secundario", type: "button", onclick: () => {
    semFiltros(); limparBusca(); mostrar(); $("#busca")?.focus();
  } }, filtro.q ? "Limpar busca e filtros" : "Limpar filtros"));

function resultados(itens, escolhido) {
  if (!itens.length) return [nadaAqui(`Nada com “${filtro.q}”. A busca olha títulos e conteúdo; tente outra palavra`)];
  const ordem = [...achados.keys()];
  const aviso = entendido.length > 0 && el("p", { class: "meta aviso-busca" }, `Nada com ${entendido.map(([a]) => `“${a}”`).join(" nem ")}. Mostrando ${entendido.map(([, b]) => b.map(p => `“${p}”`).join(" ou ")).join(" e ")}`);
  return [aviso, ...secoes([["Encontrados", itens.sort((a, b) => ordem.indexOf(a.id) - ordem.indexOf(b.id))]], escolhido)].filter(Boolean);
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
      guardarAchados(r);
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
  modo === "pro" && largo.matches      // o mapa já está na tela
    ? el("button", { class: "secundario", type: "button", onclick: () => ir("triagem") }, `Triagem (${naCaixa().length})`)
    : el("button", { class: "secundario", type: "button", onclick: () => ir("mapa") }, "Mapa"),
  el("button", { class: "primario", type: "button", onclick: abrirCaptura }, "Capturar")));

// ------------------------------------------------------ lembretes e começo

const SEMANA = 7 * 86400000;
const adiado = chave => { try { return Number(localStorage.getItem(chave)) > Date.now(); } catch { return false; } };
const focos = () => dados.semana.focos.map(i => porId.get(i)).filter(Boolean);

// Três passos tirados do que já existe no cérebro: feitos os três, somem sozinhos.
function passos() {
  const caixa = dados.itens.filter(i => i.tipo === "inbox");
  return [
    ["Guarde uma ideia", "Do jeito que vier, sem escolher lugar", caixa.length > 0, () => abrirCaptura()],
    ["Organize a caixa de entrada", "Cada captura vira tarefa, nota ou fonte", caixa.some(i => i.grupo !== "inbox"), () => ir("triagem"), caixa.length > 0],
    ["Crie uma tarefa", "Com prazo, ela aparece no dia certo", dados.itens.some(i => i.tipo === "task"), () => abrirCaptura("tarefa")],
  ];
}
const comecando = () => dados.itens.filter(i => i.no_mapa).length < 30 && !adiado("sem-passos") && passos().some(p => !p[2]);
function cartaoPassos() {
  if (!comecando()) return null;
  return el("section", { class: "cartao passos", "aria-label": "Primeiros passos" },
    el("div", { class: "cabeca-passos" }, el("h2", {}, "Primeiros passos"),
      el("button", { class: "discreto", type: "button", onclick: () => { guardar("sem-passos", Date.now() + 520 * SEMANA); mostrar(); } }, "Dispensar")),
    el("ol", {}, ...passos().map(([t, d, feito, fazer, pode = true]) => el("li", { class: feito && "feito" },
      icone(feito ? "circle-check" : "circle"), el("div", {}, el("p", {}, t, feito && el("span", { class: "so-leitor" }, ", feito")), !feito && el("p", { class: "meta" }, d)),
      !feito && pode && el("button", { class: "secundario", type: "button", onclick: fazer }, "Fazer")))));
}

async function verCopia() { try { copia = await pedir("/api/copia"); } catch { /* o aviso do painel encerrado já aparece */ } }
function lembreteCopia() {
  if (!copia?.avisar || adiado("sem-copia")) return null;
  return el("section", { class: "lembrete", "aria-label": "Cópia de segurança" }, icone("cloud-upload"),
    el("div", {}, el("p", {}, copia.remoto ? `Há ${copia.dias} dias sem cópia fora do computador` : "Este cérebro só existe no computador"),
      !copia.remoto && el("p", { class: "meta" }, "Peça ao Claude para criar um repositório privado para ele")),
    el("div", { class: "elos" }, copia.remoto && el("button", { class: "elo", type: "button", onclick: aoGravar(() => noCerebro("sincronizar")) }, "Sincronizar"),
      el("button", { class: "discreto", type: "button", onclick: () => { guardar("sem-copia", Date.now() + SEMANA); mostrar(); } }, "Agora não")));
}
// Gravar ou sincronizar o cérebro inteiro. Não tem desfazer: nada do que existe muda.
async function noCerebro(acao) {
  const frase = { gravar: "Tudo gravado no histórico", sincronizar: "Cópia em dia" }[acao];
  if (!await gravarAcao(async () => { copia = await pedir("/api/cerebro", { acao }); }, () => noCerebro(acao))) return;
  await atualizar(); mostrar(); recado(frase);
}

const cerebroVazio = () => el("p", { class: "vazio" }, dados.itens.length
  ? "Nada em aberto. O que você capturar aparece aqui"
  : "Este cérebro ainda não tem conteúdo. Capture a primeira ideia para começar");

// ------------------------------------------------------------------ telas

// Zen: a volta tem um traço por pendência de hoje, e o do centro é o mais grosso.
// Sem pendência, a volta fica inteira e quieta, com o próximo assunto no meio.
let focoZen = null;
function volta(fila, atual) {
  const feitos = feitosDeHoje();
  const R = 220, ponto = a => `${(240 + R * Math.cos(a)).toFixed(1)} ${(240 + R * Math.sin(a)).toFixed(1)}`;
  const s = desenho("svg", { viewBox: "0 0 480 480", class: "volta", role: "group", "aria-label": "Pendências de hoje" });
  if (fila.length + feitos.length < 2) {
    s.append(desenho("circle", { cx: 240, cy: 240, r: R, class: `traco ${fila[0]?.grupo ?? "quieto"} ${fila.length ? "atual" : ""}` }));
    s.setAttribute("aria-hidden", "true");
    return s;
  }
  const passo = Math.PI * 2 / (fila.length + feitos.length), meio = passo / 2 - Math.min(0.07, passo * 0.22);
  fila.forEach((it, k) => {
    const a = -Math.PI / 2 + k * passo, d = `M${ponto(a - meio)}A${R} ${R} 0 0 1 ${ponto(a + meio)}`;
    const focar = () => { focoZen = it.id; telaZen(); tela.querySelector(`[data-k="${k}"]`).focus(); };
    s.append(desenho("g", { role: "button", tabindex: 0, "data-k": k, "aria-label": it.titulo, "aria-pressed": it === atual, onclick: focar,
      onkeydown: e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); focar(); } } },
      desenho("title", {}, it.titulo), desenho("path", { d, class: "toque" }),
      desenho("path", { d, class: `traco ${it.grupo} ${it === atual ? "atual" : ""}` })));
  });
  feitos.forEach((it, j) => {
    const a = -Math.PI / 2 + (fila.length + j) * passo;
    s.append(desenho("g", { class: "feito" }, desenho("title", {}, `Feito: ${it.titulo}`), desenho("path", { d: `M${ponto(a - meio)}A${R} ${R} 0 0 1 ${ponto(a + meio)}`, class: "traco" })));
  });
  return s;
}

function telaZen() {
  const ab = abertos(), hoje = paraHoje();
  const grupo = GRUPOS.find(([g]) => ab.some(i => i.grupo === g));
  const it = hoje.find(i => i.id === focoZen) ?? hoje[0] ?? focos()[0] ?? ab.filter(i => i.grupo === grupo?.[0]).sort(porOrdem)[0];
  let foco;
  const passo = !it && comecando() && passos().find(p => !p[2]);
  if (passo) foco = el("div", { class: "foco" }, el("span", { class: "etiqueta" }, "Para começar"), el("p", { class: "grande" }, passo[0]), el("p", { class: "meta" }, passo[1]));
  else if (!it) foco = el("div", { class: "foco" }, icone("circle-check"), el("p", { class: "grande" }, "Nada em aberto"), el("p", { class: "meta" }, "O que você capturar aparece aqui"));
  else {
    const motivo = !hoje.includes(it) && focos().includes(it) ? "Foco da semana" : { inbox: "Na caixa de entrada", tarefa: "Próxima tarefa", decisao: "Decisão em aberto", rascunho: "Nota em rascunho" }[it.grupo]
      ?? GRUPOS.find(([g]) => g === it.grupo)[1];
    foco = el("button", { class: "foco", type: "button", onclick: () => ir(`item/${it.id}`) },
      el("span", { class: `etiqueta ${it.grupo}` }, it.grupo === "atrasado" ? `Venceu ${quando(it.prazo)}` : motivo),
      el("span", { class: "grande" }, it.titulo),
      el("span", { class: "meta" }, [nomeAreas(it), hoje.length > 0 && [feitosDeHoje().length > 0 && plural(feitosDeHoje().length, "feito", "feitos"), hoje.includes(it) && `${hoje.length === 1 ? "falta 1" : `faltam ${hoje.length}`} para hoje`].filter(Boolean).join(", ")].filter(Boolean).join(" · ")));
  }
  const [principal, segunda] = it ? acoesDe(it) : [];
  const [rotulo, fazer] = principal ?? (it ? ["Abrir", () => ir(`item/${it.id}`)] : passo ? ["Começar", passo[3]] : ["Capturar", abrirCaptura]);
  tela.replaceChildren(
    el("header", { class: "topo" }, el("h1", { "aria-label": "Cosmos" }), botaoIcone("settings", "Ajustes", () => ir("ajustes"))),
    el("div", { class: "zen" }, el("div", { class: "palco" }, volta(hoje, it), el("div", { class: "foco-caixa" }, foco,
      segunda && el("button", { class: "discreto", type: "button", onclick: segunda[1] }, segunda[0])))),
    el("footer", { class: "base-zen" }, el("div", { class: "coluna" }, lembreteCopia(),
      el("div", { class: "elos" }, el("button", { class: "discreto", type: "button", onclick: () => ir("lista") }, ab.length ? `Ver tudo em aberto (${ab.length})` : "Buscar no cérebro"),
        it && el("button", { class: "discreto", type: "button", onclick: abrirCaptura }, "Capturar")),
      el("button", { class: "primario", type: "button", onclick: principal ? aoGravar(fazer) : fazer }, rotulo))));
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
  const lista = el("div");
  const preencher = () => {
    const ab = abertos().sort(porOrdem);
    // Em tela larga, o que pede atenção agora fica à esquerda e o resto à direita.
    const lados = [i => URGENTE.includes(i.grupo) || i.grupo === "habito", i => !URGENTE.includes(i.grupo) && i.grupo !== "habito"]
      .map(f => ab.filter(f)).filter(l => l.length);
    lista.className = !achados && lados.length > 1 ? "lados" : "coluna";
    lista.replaceChildren(...(achados ? resultados(dados.itens.filter(passa))
      : ab.length ? lados.map(l => el("div", {}, ...secoes(secoesAbertas(l)))) : comecando() ? [] : [cerebroVazio()]));
  };
  const cabeca = rota()[0] === "lista" && modo === "zen" ? topo("Em aberto")
    : el("header", { class: "topo" }, el("h1", {}, "Cosmos"), botaoIcone("settings", "Ajustes", () => ir("ajustes")));
  tela.replaceChildren(cabeca, el("div", { class: "rolagem abertas" }, el("div", { class: "coluna" }, campoBusca(preencher), cartaoPassos(), lembreteCopia()), lista), base());
  preencher();
}

function filtros(aoMudar) {
  const caixa = el("div", { class: "filtros" });
  const chips = el("div", { class: "chips", role: "group", "aria-label": "Filtros" });
  const seletor = (nome, campo, vazio, opcoes) => {
    const s = el("select", { class: `chip ${filtro[campo] ? "ativo" : ""}`, "aria-label": nome, onchange: () => {
      filtro[campo] = s.value === "*" ? "" : s.value || vazio; montar(); aoMudar();
    } }, ...opcoes.map(([v, t]) => el("option", { value: v }, t)));
    s.value = filtro[campo] === "" && vazio === null ? "*" : filtro[campo] ?? "";
    if (s.value === "*") s.classList.add("ativo");
    return s;
  };
  const montar = () => {
    const foco = [...chips.children].indexOf(document.activeElement);
    const tipos = [...new Set(dados.itens.filter(i => i.no_mapa).map(i => i.tipo))]
      .map(t => [t, TIPOS[t] ?? t]).sort((a, b) => a[1].localeCompare(b[1]));
    const semArea = dados.itens.some(i => i.no_mapa && !i.area);
    chips.replaceChildren(
      ...[["tudo", "Tudo"], ["hoje", "Para hoje"], ["aberto", "Em aberto"], ["parado", "Parados", `Sem mudança há mais de ${dados.dias_parado} dias`]]
        .map(([v, t, title]) => el("button", { class: "chip", type: "button", title, "aria-pressed": String(filtro.situacao === v),
          onclick: () => { filtro.situacao = v; montar(); aoMudar(); } }, t)),
      seletor("Tipo", "tipo", "", [["", "Todos os tipos"], ...tipos]),
      ...(areasEmUso().length ? [seletor("Área", "area", null, [["", "Todas as áreas"],
        ...areasEmUso().map(a => [a.slug, a.titulo]), ...(semArea ? [["*", "Sem área"]] : [])])] : []),
      seletor("Período", "periodo", "", [["", "Qualquer data"], ...PERIODOS]));
    if (foco >= 0) chips.children[foco]?.focus();
  };
  montar();
  caixa.append(campoBusca(aoMudar), chips);
  caixa.refazer = montar;
  return caixa;
}

function dadosDoMapa() {
  mapa.dados(dados.itens.filter(i => i.no_mapa), dados.ligacoes,
    dados.areas.filter(a => !a.arquivada || dados.itens.some(i => i.area === a.slug)), dados.hoje, paraHoje().length);
}
function caixaMapa(aoMudar) {
  const disco = el("div", { class: "disco" });
  const legenda = [["atrasado", "Atrasado"], ["hoje", "Para hoje"], ["aberto", "Em aberto"], ["quieto", "Sem pendência"], ["projeto", "Projeto"], ["pessoa", "Pessoa"]];
  const caixa = el("div", { class: "mapa" }, disco, el("div", { class: "pe" },
    el("ul", { class: "legenda" }, ...legenda.map(([m, t]) => el("li", {}, simbolo(m), t)), el("li", {}, "Centro: mais recente")),
    el("div", { class: "controles" }, botaoIcone("minus", "Afastar", () => mapa.zoom(1 / 1.4)),
      botaoIcone("plus", "Aproximar", () => mapa.zoom(1.4)), botaoIcone("maximize", "Mostrar tudo", () => mapa.enquadrar()))));
  const dica = el("p", { class: "meta dica-mapa", hidden: true }, "Os números são itens por área e período. Aproxime ou escolha uma área para ver cada um");
  caixa.insertBefore(dica, disco.nextSibling);
  mapa = new Mapa(disco, {
    aoAgrupar: sim => { dica.hidden = !sim; },
    aoEscolher: id => ir(`item/${id}`),
    aoFiltrarArea: slug => { filtro.area = filtro.area === slug ? null : slug; aoMudar(); },
    aoCentro: () => { filtro.situacao = filtro.situacao === "hoje" ? "tudo" : "hoje"; aoMudar(); },
  });
  dadosDoMapa();
  return caixa;
}

// O que pede atenção primeiro; o resto, por dia.
function porDia(itens, id) {
  if (filtro.situacao === "aberto" || filtro.situacao === "hoje") return secoes(secoesAbertas(itens.sort(porOrdem)), id);
  const dias = new Map(URGENTE.map(g => [GRUPOS.find(([x]) => x === g)[1], itens.filter(i => i.grupo === g).sort(porOrdem)]));
  for (const it of itens.filter(i => !URGENTE.includes(i.grupo)).sort((a, b) => b.atualizado.localeCompare(a.atualizado))) {
    const r = rotuloDia(it.dia);
    dias.has(r) ? dias.get(r).push(it) : dias.set(r, [it]);
  }
  return secoes([...dias], id);
}

let pro = null;
function telaPro() {
  const mudou = () => atualizarPro(rota()[0] === "item" ? rota()[1] : null, false);
  const f = filtros(mudou);
  pro = { f, lista: el("div"), rolagem: null, painel: el("aside", { class: "painel", "aria-label": "Detalhes" }), item: null };
  pro.rolagem = el("div", { class: "rolagem" }, pro.lista);
  pro.corpo = el("div", { class: "pro" }, pro.rolagem, caixaMapa(mudou), pro.painel);
  tela.replaceChildren(
    el("header", { class: "topo" }, el("h1", {}, "Cosmos"), botaoIcone("activity", "Cockpit", () => ir("saude")),
      botaoIcone("settings", "Ajustes", () => ir("ajustes"))),
    f, pro.corpo, base());
}

function atualizarPro(id, focar) {
  pro.f.refazer();
  const itens = dados.itens.filter(passa);
  let conteudo;
  if (achados) conteudo = resultados(itens, id);
  else if (!dados.itens.length) conteudo = [cerebroVazio()];
  else if (!itens.length) conteudo = [nadaAqui("Nenhum item com estes filtros")];
  else conteudo = porDia(itens, id);
  const onde = pro.rolagem.scrollTop;
  pro.lista.replaceChildren(...conteudo);
  pro.rolagem.scrollTop = onde;
  mapa.mostrar({ passa, escolhido: id, area: filtro.area });
  pro.corpo.classList.toggle("com-item", !!id);
  pro.painel.hidden = !id;
  if (pro.item !== id) { pro.item = id; pro.painel.scrollTop = 0; }
  if (id) carregarItem(id, pro.painel, botaoIcone("x", "Fechar detalhes", () => ir("")), focar);
  else pro.painel.replaceChildren();
}

function telaMapa() {
  if (!dados.itens.some(i => i.no_mapa)) { tela.replaceChildren(topo("Mapa"), cerebroVazio()); return; }
  const lista = el("div", { class: "ao-lado" });
  const mudou = () => {
    f?.refazer();
    const filtrado = achados || filtro.area !== null || filtro.tipo || filtro.periodo || filtro.situacao !== "tudo";
    const itens = dados.itens.filter(passa), hoje = paraHoje();
    const nome = filtro.area ? nomeArea(filtro.area) : filtro.area === "" && "Sem área";
    lista.replaceChildren(
      ...(nome ? [el("div", { class: "escolhida" }, el("h2", {}, nome),
        botaoIcone("x", "Voltar a todas as áreas", () => { filtro.area = null; mudou(); }))] : []),
      ...(achados ? resultados(itens) : !filtrado ? hoje.length ? secoes([["Para hoje", hoje]])
        : [el("p", { class: "vazio" }, "Nada para hoje. Escolha uma área no mapa para ver os itens dela")]
        : itens.length ? porDia(itens) : [nadaAqui("Nenhum item com estes filtros")]));
    mapa.mostrar({ passa, escolhido: null, area: filtro.area });
  };
  const f = modo === "pro" && filtros(mudou);
  if (!f) { filtro.q = ""; achados = null; }
  tela.replaceChildren(...[topo("Mapa"), f, el("div", { class: "rolagem tela-mapa" }, caixaMapa(mudou), lista)].filter(Boolean));
  mudou();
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
  const seletor = (nome, opcoes, atual, mudou) => {
    const todas = atual in opcoes ? opcoes : { [atual]: SITUACOES[atual] ?? atual, ...opcoes };
    const s = el("select", { class: "campo", "aria-label": nome, onchange: () => mudou(s.value) },
      ...Object.entries(todas).map(([v, t]) => el("option", { value: v }, t)));
    s.value = atual;
    return s;
  };
  const nomes = Object.fromEntries([["", it.area && !it.area_propria ? `${nomeArea(it.area)} (do projeto)` : "Sem área"], ...areasEmUso().map(a => [a.slug, a.titulo])]);
  const mudarArea = v => escolher(id, { area: v }, v ? `Área: ${nomes[v]}` : "Área retirada");
  const areaCampo = it.areas.length < 2 && it.tipo !== "inbox" && !it.caminho.startsWith("runtime/") && (it.area_propria in nomes) && seletor("Área", nomes, it.area_propria, mudarArea);
  const ficha = it.tipo === "task" ? [
    ["Situação", seletor("Situação", deTarefa(), it.situacao, v => escolher(id, { situacao: v }, `Situação: ${SITUACOES[v].toLowerCase()}`))],
    ["Prazo", el("button", { class: "campo", type: "button", onclick: () => abrirAdiar(it) }, it.prazo ? el("span", {}, `${dataCurta(it.prazo)}, `, el("span", { class: it.grupo === "atrasado" && "atrasado" }, quando(it.prazo))) : "Sem prazo", icone("calendar"))],
    ["Repete", (it.prazo || it.repete) && seletor("Repete", REPETE, it.repete, v => escolher(id, { repete: v }, v ? `Repete: ${REPETE[v].toLowerCase()}` : "Não repete mais"))],
    ["Prioridade", seletor("Prioridade", PRIORIDADES, it.prioridade || "normal", v => escolher(id, { prioridade: v }, `Prioridade: ${PRIORIDADES[v].toLowerCase()}`))],
    ["Área", areaCampo || nomeAreas(it)], ["Atualizado", quando(it.dia)],
  ].filter(([, v]) => v) : [
    ["Situação", (SITUACOES[it.situacao] ?? it.situacao) + (it.motivo_bloqueio ? `: ${it.motivo_bloqueio}` : "")],
    ["Prazo", porId.has(id) && etiquetaPrazo(porId.get(id)) || it.prazo && quando(it.prazo)], ["Área", areaCampo || nomeAreas(it)], ["Registros", resumo(it)],
    ["Quem é", it.resumo?.relationship], ["Aniversário", it.resumo?.birthday && aniversario(it.resumo.birthday)],
    ["Maturidade", it.tipo === "note" && (MATURIDADE[it.autoridade] ?? it.autoridade)],
    ["Atualizado", quando(it.dia)],
  ].filter(([, v]) => v);
  const acoes = acoesDe(it);
  const saem = dados.ligacoes.filter(l => l.de === id), chegam = dados.ligacoes.filter(l => l.para === id);
  const bloco = (titulo, alvos) => alvos.length > 0 && el("section", {}, el("h3", {}, titulo), ...alvos.map(a => linha(porId.get(a))));
  const porTipo = Map.groupBy ? Map.groupBy(saem, l => ELOS[l.tipo] ?? "Ligado a")
    : saem.reduce((m, l) => { const k = ELOS[l.tipo] ?? "Ligado a"; m.set(k, [...(m.get(k) ?? []), l]); return m; }, new Map());
  const titulo = el("h1", { tabindex: "-1" }, it.titulo);
  const repetido = it.corpo.trim() === it.titulo;
  lugar.replaceChildren(el("article", { class: "item" },
    el("div", { class: "cabeca" }, el("div", {}, fechar && el("p", { class: "meta" }, TIPOS[it.tipo] ?? it.tipo), titulo), fechar),
    el("dl", { class: "ficha" }, ...ficha.flatMap(([k, v]) => [el("dt", {}, k), el("dd", { class: v.classList?.contains("campo") && "editavel" }, v)])),
    fechar && acoes.length > 0 && el("div", { class: "acoes" }, ...acoes.map(([t, f, ic]) => el("button", { class: "secundario", type: "button", onclick: aoGravar(f) }, ic && icone(ic), t))),
    blocoPropostas(it),
    !repetido && it.corpo.trim() && markdown(it.corpo, elo),
    ...[...porTipo].map(([t, ls]) => bloco(t, ls.map(l => l.para))),
    bloco("Citado por", chegam.map(l => l.de)),
    !saem.length && !chegam.length && it.no_mapa && el("p", { class: "meta" }, "Ainda sem ligação com outros itens"),
    !dados.celular && el("div", { class: "arquivo" }, el("code", { title: it.caminho }, it.caminho), el("button", { class: "discreto", type: "button", onclick: async () => {
      try { await pedir("/api/abrir", { id }); recado("Arquivo aberto no seu editor"); } catch (e) { avisar(e.message); } } }, "Abrir arquivo"))));
  if (!fechar) {
    tela.querySelector(".base")?.remove();
    if (acoes.length) tela.append(el("footer", { class: "base" }, el("div", { class: `coluna ${acoes.length < 2 ? "uma" : ""}` },
      ...[...acoes].reverse().map(([t, f], k) => el("button", { class: k === acoes.length - 1 ? "primario" : "secundario", type: "button", onclick: aoGravar(f) }, t)))));
  }
  if (focar) titulo.focus({ preventScroll: true });
}

// Partes de cada área, de 0 a 1; `so` limita o que entra na conta.
const MEDIDAS = [
  ["Em movimento", "mexido nos últimos 30 dias", i => i.dia && distancia(i.dia) >= -30],
  ["Ligado", "com pelo menos uma ligação", (i, ligados) => ligados.has(i.id)],
  ["Em dia", "das tarefas abertas, sem prazo vencido", i => i.grupo !== "atrasado", i => i.tipo === "task" && i.grupo],
];
let medida = 0;

function radar(areas, valores) {
  const X = 220, Y = 170, R = 124, n = areas.length;
  const ponto = (k, v, mais = 0) => { const a = -Math.PI / 2 + k * Math.PI * 2 / n; return [X + (R * v + mais) * Math.cos(a), Y + (R * v + mais) * Math.sin(a)]; };
  const volta = v => areas.map((_, k) => ponto(k, Array.isArray(v) ? v[k] : v).map(z => z.toFixed(1)).join(" ")).join(",");
  return desenho("svg", { viewBox: "0 0 440 340", class: "radar", role: "img", "aria-label": `Radar das áreas: ${MEDIDAS[medida][0]}. A tabela traz os mesmos valores` },
    ...[0.25, 0.5, 0.75, 1].map(v => desenho("polygon", { points: volta(v), class: "grade" })),
    ...areas.map((a, k) => { const [x, y] = ponto(k, 1); return desenho("path", { d: `M${X} ${Y}L${x} ${y}`, class: "grade" }); }),
    desenho("polygon", { points: volta(valores), class: "parte" }),
    ...areas.map((a, k) => { const [x, y] = ponto(k, valores[k]);
      return desenho("circle", { cx: x, cy: y, r: 4, class: "ponta" }, desenho("title", {}, `${a.titulo}: ${Math.round(valores[k] * 100)}%`)); }),
    ...areas.map((a, k) => { const [x, y] = ponto(k, 1, 14);
      return desenho("text", { x, y: y + 4, "text-anchor": Math.abs(x - X) < 9 ? "middle" : x > X ? "start" : "end" },
        a.titulo.length > 13 ? a.titulo.slice(0, 12).trimEnd() + "…" : a.titulo); }));
}

function cartaoAreas(areas) {
  const cartao = el("section", { class: "cartao inteiro" });
  const ligados = new Set(dados.ligacoes.flatMap(l => [l.de, l.para]));
  const montar = () => {
    const [nome, explica, conta, so] = MEDIDAS[medida];
    const valores = areas.map(a => {
      const itens = dados.itens.filter(i => i.areas.includes(a.slug) && !i.arquivado && (!so || so(i)));
      return itens.length ? itens.filter(i => conta(i, ligados)).length / itens.length : null;
    });
    // Sem o que medir não é zero: a área fica fora do desenho, e a tabela diz por quê.
    const medidas = areas.map((a, k) => [a, valores[k]]).filter(([, v]) => v !== null);
    cartao.replaceChildren(el("h2", {}, "Áreas da vida"),
      el("div", { class: "chips", role: "group", "aria-label": "Medida" }, ...MEDIDAS.map(([t], k) => el("button", { class: "chip", type: "button",
        "aria-pressed": String(k === medida), onclick: () => { medida = k; montar(); cartao.querySelectorAll(".chip")[k].focus(); } }, t))),
      el("p", { class: "meta" }, `Parte de cada área: ${explica}`),
      el("div", { class: "areas" }, medidas.length > 2 && medidas.length < 13 && radar(medidas.map(m => m[0]), medidas.map(m => m[1])),
        el("div", { class: "rolagem-x" }, el("table", {},
          el("thead", {}, el("tr", {}, ...["Área", "Itens", "Abertos", "Atrasados", nome].map(t => el("th", { scope: "col" }, t)))),
          el("tbody", {}, ...areas.map((a, k) => el("tr", {}, el("td", {}, a.titulo, el("span", { class: "meta" }, a.ultimo ? quando(a.ultimo) : "sem movimento")),
            el("td", {}, String(a.itens)), el("td", {}, String(a.abertos)),
            el("td", { class: a.atrasados > 0 && "atrasado" }, String(a.atrasados)),
            el("td", {}, valores[k] === null ? "nada a medir" : `${Math.round(valores[k] * 100)}%`))))))));
  };
  montar();
  return cartao;
}

let restoAberto = false;
async function telaSaude(mesma) {
  const lugar = mesma && tela.querySelector(".cockpit") || el("div", { class: "cockpit" }, el("p", { class: "vazio" }, "Verificando"));
  if (!lugar.isConnected) tela.replaceChildren(topo("Cockpit"), el("div", { class: "rolagem" }, lugar));
  const n = numeroTela;
  let s;
  try { s = await pedir("/api/saude"); } catch (e) { lugar.replaceChildren(el("p", { class: "vazio" }, e.message)); return; }
  if (n !== numeroTela) return;
  const NOMES = { ok: "Em ordem", atencao: "Atenção", problema: "Problema" };
  const verTudo = () => { semFiltros(); filtro.situacao = "hoje"; ir(modo === "pro" ? "" : "lista"); };
  const RESOLVE = { atrasados: ["Ver atrasados", verTudo], triagem: ["Fazer triagem", () => ir("triagem")],
    gravar: ["Gravar agora", aoGravar(() => noCerebro("gravar"))], sincronizar: ["Sincronizar", aoGravar(() => noCerebro("sincronizar"))] };
  const copiar = async comando => {
    try { await navigator.clipboard.writeText(comando); recado(`Copiado: ${comando}`); } catch { recado(`Rode no terminal: ${comando}`); }
  };
  const verifica = v => {
    const [rotulo, fazer] = RESOLVE[v.acao] ?? (v.comando ? ["Copiar comando", () => copiar(v.comando)] : []);
    return el("div", { class: "verifica" }, icone(v.estado === "ok" ? "circle-check" : "triangle-alert", v.estado),
      el("div", {}, el("h3", {}, v.titulo), el("p", { class: "meta" }, `${NOMES[v.estado]}: ${v.detalhe}`),
        !fazer && (v.itens?.length || v.linhas?.length) > 0 && el("details", {}, el("summary", {}, "Ver quais"),
          ...[...new Set(v.itens)].filter(i => porId.has(i)).map(i => linha(porId.get(i))), ...v.linhas.map(l => el("p", { class: "meta" }, l)))),
      fazer && el("button", { class: "secundario", type: "button", onclick: fazer }, rotulo));
  };
  const todas = [...s.verificacoes, ...s.sistema], certas = todas.filter(v => v.estado === "ok").length;
  const peso = { problema: 0, atencao: 1, ok: 2 };
  const pendentes = todas.filter(v => v.estado !== "ok").sort((a, b) => peso[a.estado] - peso[b.estado]);
  const hoje = paraHoje(), vencidos = hoje.filter(i => i.grupo === "atrasado").length;
  const indicador = (rotulo, valor, classe, resto) => el("div", { class: "indicador" }, el("p", { class: "meta" }, rotulo),
    el("p", { class: `numero ${classe}` }, String(valor), resto && el("span", { class: "meta" }, resto)));
  const recentes = tipo => dados.itens.filter(i => i.tipo === tipo && !i.arquivado).sort((a, b) => b.atualizado.localeCompare(a.atualizado)).slice(0, 4);
  const cartao = (titulo, ...conteudo) => el("section", { class: "cartao" }, el("h2", {}, titulo), ...conteudo);
  const habitos = dados.itens.filter(i => i.tipo === "habit" && i.situacao === "active" && !i.arquivado && i.resumo);
  lugar.replaceChildren(...[
    el("section", { class: "cartao inteiro indicadores", "aria-label": "Resumo" },
      indicador("Atrasados", vencidos, vencidos ? "atrasado" : ""), indicador("Vencem hoje ou esperam você", hoje.length - vencidos, hoje.length - vencidos ? "hoje" : ""),
      indicador("Em aberto", abertos().length, "destaque"), indicador("Verificações em ordem", certas, "", ` de ${todas.length}`)),
    cartao("Pede ação", ...(pendentes.length ? pendentes.map(verifica)
      : [el("div", { class: "verifica" }, icone("circle-check", "ok"), el("div", {}, el("p", {}, "Nada pede ação agora")))])),
    cartao("Para hoje", ...(hoje.length ? hoje.slice(0, 5).map(i => linha(i)) : [el("p", { class: "meta" }, "Nada para hoje")]),
      hoje.length > 5 && el("button", { class: "discreto", type: "button", onclick: verTudo }, `Ver os ${hoje.length}`)),
    el("div", { class: "pilha" }, cartao("Focos da semana", ...(focos().length ? focos().map(i => linha(i)) : []),
      el("p", { class: "meta" }, `${dados.semana.revisao ? `Última revisão ${quando(dados.semana.dia)}. ` : ""}${focos().length ? "" : "Para revisar a semana e escolher até três focos, use /semana no Claude"}`)),
      s.rotinas.length > 0 && cartao("Rotinas", ...s.rotinas.map(linhaRotina)),
      habitos.length > 0 && cartao("Hábitos da semana", ...habitos.map(i => {
      const { this_week: feitos, times_per_week: vezes } = i.resumo;
      return el("div", { class: "habito" }, botaoFazer(i), el("button", { class: "nome", type: "button", onclick: () => ir(`item/${i.id}`) }, i.titulo),
        el("span", { class: `pontos ${feitos >= vezes ? "completo" : ""}`, "aria-hidden": "true" }, ...Array.from({ length: Math.min(vezes, 7) }, (_, k) => el("i", { class: k < feitos && "feito" }))),
        el("span", { class: "meta" }, `${feitos} de ${vezes}`));
    }))),
    el("details", { class: "resto", open: restoAberto, ontoggle: e => { restoAberto = e.target.open; } }, el("summary", {}, "Áreas, reuniões, decisões e verificações"),
      el("div", { class: "cockpit" }, ...[
      s.areas.length > 0 && cartaoAreas(s.areas),
      ...[["Reuniões", "meeting"], ["Decisões", "decision"]].map(([t, tipo]) => [t, recentes(tipo)])
        .filter(([, l]) => l.length).map(([t, l]) => cartao(t, ...l.map(i => linha(i)))),
      s.sugestoes.length > 0 && el("section", { class: "cartao duplo" }, el("h2", {}, "Talvez falem da mesma coisa"), ...s.sugestoes.slice(0, 4).map(g => el("div", { class: "par" },
        linha(porId.get(g.de)), linha(porId.get(g.para)), el("p", { class: "meta" }, `Em comum: ${g.termos.join(", ")}`)))),
        cartao("Verificações",
          el("div", { class: "medidor", role: "img", "aria-label": `${certas} de ${todas.length} verificações em ordem` },
            ...todas.map(v => v.estado).sort((a, b) => peso[b] - peso[a]).map(v => el("i", { class: v }))),
          ...todas.filter(v => v.estado === "ok").map(verifica)),
      ].filter(Boolean))),
  ].filter(Boolean));
}

function telaAjustes() {
  const escolha = (nome, opcoes, atual, aoMudar) => el("div", { class: "cartao", role: "radiogroup", "aria-label": nome },
    ...Object.entries(opcoes).map(([v, t]) => el("label", { class: "opcao" },
      el("input", { type: "radio", name: nome, value: v, checked: v === atual, onchange: () => aoMudar(v) }),
      Array.isArray(t) ? el("span", {}, t[0], el("br"), el("span", { class: "meta" }, t[1])) : t)));
  tela.replaceChildren(topo("Ajustes"), el("div", { class: "rolagem" }, el("div", { class: "coluna" },
    el("h2", { class: "secao" }, "Modo"), escolha("Modo", MODOS, modo, v => {
      modo = v; guardar("modo", v);
      if (v !== "pro") semFiltros();
      if (v === "zen") { filtro.q = ""; achados = null; }
    }),
    el("h2", { class: "secao" }, "Aparência"), escolha("Aparência", TEMAS, tema, v => { tema = v; guardar("tema", v); aplicarTema(); }),
    el("h2", { class: "secao" }, "Este cérebro"), el("div", { class: "cartao" },
      el("div", { class: "verifica" }, el("div", {}, el("h2", {}, dados.cerebro),
        el("p", { class: "meta" }, `${plural(dados.itens.length, "item", "itens")}, ${plural(dados.ligacoes.length, "ligação", "ligações")} e ${plural(areasEmUso().length, "área", "áreas")}. Cada mudança feita aqui entra no histórico do Git`))),
      el("button", { class: "discreto", type: "button", onclick: () => ir("saude") }, "Abrir o cockpit")),
    el("h2", { class: "secao" }, dados.celular ? "Este aparelho" : "No celular"), dados.celular ? esteAparelho() : cartaoAparelhos())));
}

function esteAparelho() {
  const presos = dados.so_no_computador;
  return el("div", { class: "cartao" }, el("div", { class: "verifica" }, el("p", { class: "meta" }, "Você está vendo o cérebro do seu computador, pela rede privada",
    presos > 0 && `. ${plural(presos, "item fica", "itens ficam")} só nele`)),
    el("button", { class: "discreto", type: "button", onclick: async () => { try { await pedir("/api/sair", {}); location.replace("/"); } catch (e) { avisar(e.message); } } }, "Sair deste aparelho"));
}

function cartaoAparelhos() {
  const cartao = el("div", { class: "cartao" });
  let conhecidos = null, codigo = "", vence = 0;
  const fazer = async (corpo, depois) => { try { depois(await pedir("/api/aparelhos", corpo)); await ver(); } catch (e) { avisar(e.message); } };
  const ver = async () => {
    const s = await pedir("/api/aparelhos").catch(() => null);
    if (!s) return;
    if (codigo && (Date.now() > vence || s.aparelhos.some(a => !conhecidos?.includes(a.id)))) {
      if (Date.now() <= vence) recado("Aparelho autorizado");
      codigo = "";
    }
    if (!codigo) conhecidos = s.aparelhos.map(a => a.id);
    const naData = t => quando(new Date(t * 1000).toLocaleDateString("sv-SE"));
    cartao.replaceChildren(...(s.ligado ? [
      el("div", { class: "verifica" }, el("div", {}, el("p", {}, s.endereco.slice(8)), el("p", { class: "meta" }, "Abra este endereço no celular, com a rede privada ligada nele"))),
      ...s.aparelhos.map(a => el("div", { class: "verifica" }, el("div", {}, el("p", {}, a.nome), el("p", { class: "meta" }, `Autorizado ${naData(a.criado)}, usado ${naData(a.visto)}`)),
        el("button", { class: "secundario", type: "button", onclick: () => fazer({ acao: "retirar", id: a.id }, () => recado(`${a.nome} não abre mais o cérebro`)) }, "Retirar"))),
      codigo ? el("div", { class: "codigo", role: "status" }, el("p", { class: "meta" }, "Digite no celular. Vale uma vez, por cinco minutos"), el("p", { class: "numero" }, `${codigo.slice(0, 4)} ${codigo.slice(4)}`))
        : el("button", { class: "discreto", type: "button", onclick: () => fazer({ acao: "codigo" }, r => { codigo = r.codigo; vence = Date.now() + 300000; }) }, "Autorizar um aparelho"),
    ] : [el("div", { class: "verifica" }, el("div", {}, el("p", {}, "Desligado"),
      el("p", { class: "meta" }, "O painel só abre neste computador. Para usar no celular, pela sua rede privada, use /celular no Claude")))]));
  };
  ver();
  const ciclo = setInterval(() => cartao.isConnected ? codigo && ver() : clearInterval(ciclo), 2500);
  return cartao;
}

// ------------------------------------------------------------- agir

const PRIORIDADES = { critical: "Crítica", high: "Alta", normal: "Normal", low: "Baixa" };
// Sem "Bloqueada": bloqueio pede um motivo, e quem o grava é o runtime. Se a tarefa já estiver assim, aparece.
const deTarefa = () => Object.fromEntries(dados.situacoes_da_tarefa.filter(s => s !== "blocked").map(s => [s, SITUACOES[s]]));
const isoMais = n => { const d = dia(dados.hoje); d.setDate(d.getDate() + n); return d.toLocaleDateString("sv-SE"); };       // AAAA-MM-DD no fuso daqui
const segunda = () => isoMais(((8 - dia(dados.hoje).getDay()) % 7) || 7);
const dataCurta = iso => dia(iso).toLocaleDateString("pt-BR", { weekday: "short", day: "numeric", month: "short" }).replace(/\./g, "");
// O que estava para hoje e já foi concluído hoje: continua na volta do Zen, em verde.
const feitosDeHoje = () => dados.itens.filter(i => i.tipo === "task" && i.situacao === "done" && i.dia === dados.hoje && i.prazo && i.prazo <= dados.hoje);
const secaoAberta = new Set();

// Uma gravação por vez: o segundo toque num botão não vira uma segunda mudança.
let gravandoAcao = false;
async function gravarAcao(tentar, falhou) {
  if (gravandoAcao) return false;
  gravandoAcao = true;
  try { await tentar(); return true; }
  catch (e) { recado(`Não foi salvo: ${e.message}`, null, falhou, "Tentar de novo", true); return false; }
  finally { gravandoAcao = false; }
}
async function agir(id, acao, campos, frase) {
  let recibo;
  const deNovo = () => agir(id, acao, campos, frase);
  if (!await gravarAcao(async () => { ({ recibo } = await pedir("/api/acao", { id, acao, ...campos })); }, deNovo)) return false;
  await atualizar(); verCopia();
  const desfazer = async () => {
    if (!await gravarAcao(() => pedir("/api/desfazer", { recibo }))) return;
    await atualizar(); recado("Desfeito");
  };
  recado(typeof frase === "function" ? frase() : frase, null, desfazer);
  return true;
}
const mudar = (id, campos, frase) => agir(id, "mudar", campos, frase);
const escolher = async (...a) => { if (!await mudar(...a)) mostrar(); };      // não gravou: o campo volta ao que era
const concluir = it => agir(it.id, "concluir", {}, () => {
  const proxima = porId.get(porId.get(it.id)?.proxima);
  return proxima ? `Tarefa concluída. A próxima é ${dataCurta(proxima.prazo)}` : "Tarefa concluída";
});
function registrar(it) {
  const { this_week: n, times_per_week: v } = it.resumo;
  return agir(it.id, "registrar", {}, n + 1 >= v ? `Registrado. Meta da semana completa, ${n + 1} de ${v}` : `Registrado, ${n + 1} de ${v} nesta semana`);
}
// Botão de ação que grava: troca o rótulo até terminar.
function aoGravar(fazer) {
  return async e => {
    const b = e.currentTarget, antes = [...b.childNodes];
    if (gravandoAcao) return;
    const espera = setTimeout(() => b.replaceChildren("Salvando"), 300);
    try { await fazer(); } finally { clearTimeout(espera); if (b.isConnected) b.replaceChildren(...antes); }
  };
}
const registradoHoje = it => it.resumo?.last === dados.hoje;

function botaoFazer(it) {
  const habito = it.tipo === "habit", feito = habito ? registradoHoje(it) : it.situacao === "done";
  const rotulo = feito ? `${it.titulo}: ${habito ? "registrado hoje" : "concluída"}` : `${habito ? "Registrar hoje" : "Concluir"}: ${it.titulo}`;
  const b = el("button", { class: `fazer ${habito ? "de-habito" : it.grupo ?? ""} ${feito ? "feito" : ""}`, type: "button", "aria-label": rotulo, title: feito ? "Feito" : habito ? "Registrar hoje" : "Concluir",
    onclick: async e => {
      if (gravandoAcao) return;
      if (feito) { recado(habito ? "Já registrado hoje" : "Já concluída"); return; }
      b.classList.add("feito"); b.closest(".linha")?.classList.add("saindo");
      if (!matchMedia("(prefers-reduced-motion: reduce)").matches) await new Promise(r => setTimeout(r, 220));
      const ordem = [...tela.querySelectorAll(".fazer")].indexOf(b);
      const certo = await (habito ? registrar(it) : concluir(it));
      if (certo && !e.detail) tela.querySelectorAll(".fazer")[ordem]?.focus();      // veio do teclado: segue na lista
      if (!certo) { b.classList.remove("feito"); b.closest(".linha")?.classList.remove("saindo"); }
    } }, el("i", {}, icone("check")));
  return b;
}

const dAdiar = $("#adiar");
function abrirAdiar(it) {
  const por = async prazo => { dAdiar.close(); await mudar(it.id, { prazo }, prazo ? `Prazo: ${dataCurta(prazo)}` : "Prazo retirado"); };
  const op = (t, iso) => el("button", { type: "button", onclick: () => por(iso) }, t, el("span", { class: "meta" }, iso ? dataCurta(iso) : ""));
  const data = el("input", { type: "date", id: "adiar-data", min: dados.hoje, value: it.prazo >= dados.hoje && it.prazo, onchange: () => data.value && por(data.value) });
  dAdiar.replaceChildren(el("form", { method: "dialog" }, el("h2", {}, it.titulo), el("div", { class: "opcoes" },
    it.prazo !== dados.hoje && op("Hoje", dados.hoje), op("Amanhã", isoMais(1)), op("Segunda-feira", segunda()), op("Daqui a duas semanas", isoMais(14)),
    el("label", { for: "adiar-data" }, "Outra data", data), it.prazo && op("Sem prazo", "")),
    el("div", { class: "acoes" }, el("button", { type: "button", class: "secundario", onclick: () => dAdiar.close() }, "Cancelar"))));
  dAdiar.showModal();
}
dAdiar.addEventListener("click", e => { if (e.target === dAdiar) dAdiar.close(); });

// O que se faz com cada tipo. A primeira ação é a principal.
function acoesDe(it) {
  if (it.tipo === "task" && !dados.finais.includes(it.situacao)) return [["Concluir", () => concluir(it), "check"], [it.prazo ? "Adiar" : "Dar prazo", () => abrirAdiar(it)]];
  if (it.tipo === "task") return [["Reabrir", () => mudar(it.id, { situacao: "todo" }, "Tarefa reaberta")]];
  if (it.tipo === "habit" && it.situacao === "active" && !registradoHoje(it)) return [["Registrar hoje", () => registrar(it), "check"]];
  if (it.tipo === "inbox" && it.grupo) return [["Decidir", () => { atualTriagem = it.id; ir("triagem"); }]];
  if (it.tipo === "run" && it.propostas) {
    const ns = it.propostas.filter(p => p.status === "pending").map(p => p.n);
    if (ns.length > 1) return [[`Aceitar as ${ns.length}`, () => responder(it.id, ns, true)], ["Recusar todas", () => responder(it.id, ns, false)]];
  }
  return [];
}

// ---------------------------------------------------------------- rotinas
const responder = (id, ns, sim) => agir(id, sim ? "aceitar" : "recusar", { numeros: ns.join() },
  ns.length > 1 ? `${ns.length} propostas ${sim ? "aceitas" : "recusadas"}` : sim ? "Proposta aceita" : "Proposta recusada");
const RESPOSTAS = { accepted: "Aceita", declined: "Recusada", applied: "Feita pela rotina", expired: "Substituída por uma execução mais nova",
  refused: "Fora do que a rotina pode", shadow: "Só registrada, em teste" };
function frase(p) {
  const de = p.id ? `“${porId.get(p.id)?.titulo ?? p.id}”` : "";
  const prazo = p.due_date ? dataCurta(p.due_date.slice(0, 10)) : "";
  return { "task.create": `Criar a tarefa “${p.title}”${prazo && `, para ${prazo}`}`, "task.reschedule": `Mudar o prazo de ${de} para ${prazo}`,
    "task.prioritize": `Prioridade de ${de}: ${(PRIORIDADES[p.priority] ?? "").toLowerCase()}`, "task.done": `Concluir ${de}`,
    "note.create": `Guardar a nota “${p.title}”`, "inbox.archive": `Arquivar a captura ${de}` }[p.action] ?? `Uma ação que ela não tem${p.action ? ` (${p.action})` : ""}`;
}
function blocoPropostas(it) {
  if (!it.propostas?.length) return null;
  return el("section", { class: "propostas", "aria-label": "Propostas" }, el("h3", {}, "Propostas"), ...it.propostas.map(p => {
    const espera = p.status === "pending", alvo = porId.has(p.result || p.id) && (p.result || p.id);
    return el("div", { class: "proposta" }, el("div", {}, el("p", {}, frase(p)),
      (p.why || p.body) && el("p", { class: "meta" }, [p.why, p.body].filter(Boolean).join(" · ").slice(0, 400)),
      !espera && el("p", { class: "meta" }, [RESPOSTAS[p.status] ?? p.status, p.reason].filter(Boolean).join(": "))),
      el("div", { class: "elos" }, alvo && el("button", { class: "elo", type: "button", onclick: () => ir(`item/${alvo}`) }, "Ver item"),
        espera && el("button", { class: "secundario", type: "button", "aria-label": `Recusar: ${frase(p)}`, onclick: aoGravar(() => responder(it.id, [p.n], false)) }, "Recusar"),
        espera && el("button", { class: "secundario", type: "button", "aria-label": `Aceitar: ${frase(p)}`, onclick: aoGravar(() => responder(it.id, [p.n], true)) }, "Aceitar")));
  }));
}
const DIAS_EN = { mon: "seg", tue: "ter", wed: "qua", thu: "qui", fri: "sex", sat: "sáb", sun: "dom" };
const horarioClaro = h => h.replace("daily", "todo dia").replace(/mon|tue|wed|thu|fri|sat|sun/g, d => DIAS_EN[d]).replace("-", " a ").replace(/,/g, ", ").replace(/ (?=\d)/, ", ");
const diaEHora = iso => { const d = new Date(iso); return `${quando(d.toLocaleDateString("sv-SE"))}, ${d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })}`; };
function linhaRotina(r) {
  const u = r.ultima;
  const fez = u && [SITUACOES[u.situacao], u.esperam > 0 && plural(u.esperam, "proposta espera", "propostas esperam"), u.feitas > 0 && plural(u.feitas, "feita", "feitas")].filter(Boolean).join(", ");
  return el("div", { class: "linha rotina" }, icone(!r.ligada ? "circle" : r.faltou ? "triangle-alert" : "circle-check", r.ligada ? (r.faltou ? "atencao" : "ok") : ""),
    el("button", { class: "abrir", type: "button", onclick: () => ir(`item/${u?.id && porId.has(u.id) ? u.id : r.id}`) }, el("span", { class: "texto" }, el("span", { class: "titulo" }, r.nome),
      el("span", { class: "meta" }, [r.ligada ? horarioClaro(r.horario) : "Desligada", r.proxima && `próxima ${diaEHora(r.proxima)}`].filter(Boolean).join(" · ")),
      el("span", { class: "meta" }, u ? `Última ${diaEHora(u.quando)}: ${fez}${u.motivo ? `. ${u.motivo[0].toUpperCase()}${u.motivo.slice(1)}` : ""}` : "Ainda não rodou"))));
}

// ---------------------------------------------------------------- triagem
let atualTriagem = null, destino = "task", conta = {}, pulados = new Set(), campos = {};
const DESTINOS = { task: ["Tarefa", "square-check-big", "Criar tarefa", "Virou tarefa"], note: ["Nota", "file-text", "Guardar nota", "Virou nota"],
  source: ["Fonte", "link", "Guardar fonte", "Virou fonte"], archive: ["Arquivar", "archive", "Arquivar", "Arquivada"] };
const naCaixa = () => dados.itens.filter(i => i.grupo === "inbox").sort((a, b) => a.criado.localeCompare(b.criado));

function telaTriagem() {
  const todas = naCaixa(), fila = todas.filter(i => !pulados.has(i.id));
  const feitas = Object.values(conta).reduce((a, b) => a + b, 0);
  if (!fila.length) {
    const nomes = { task: ["tarefa", "tarefas"], note: ["nota", "notas"], source: ["fonte", "fontes"], archive: ["arquivada", "arquivadas"] };
    const partes = Object.entries(conta).filter(([, n]) => n).map(([k, n]) => plural(n, ...nomes[k]));
    tela.replaceChildren(topo("Triagem"), el("div", { class: "rolagem" }, el("div", { class: "coluna fim" }, icone("circle-check"),
      el("p", { class: "grande" }, todas.length ? `${plural(todas.length, "captura ficou", "capturas ficaram")} para depois` : "Caixa de entrada vazia"),
      el("p", { class: "meta" }, partes.length ? `Você decidiu ${feitas}: ${partes.join(", ")}` : "O que você capturar aparece aqui"))),
      el("footer", { class: "base" }, el("div", { class: "coluna uma" }, el("button", { class: "primario", type: "button", onclick: () => ir("") }, "Voltar ao início"))));
    return;
  }
  const it = fila.find(i => i.id === atualTriagem) ?? fila[0];
  if (campos.id !== it.id) { campos = { id: it.id, titulo: it.titulo, prazo: "", area: "" }; destino = /^https?:/.test(it.titulo) ? "source" : "task"; }
  atualTriagem = it.id;
  const total = feitas + pulados.size + fila.length, posicao = feitas + pulados.size + 1;
  const chips = (nome, opcoes, campo) => el("div", { class: "rotulo" }, nome, el("div", { class: "chips", role: "group", "aria-label": nome }, ...opcoes.map(([v, t]) =>
    el("button", { class: "chip", type: "button", "aria-pressed": String(campos[campo] === v), onclick: () => { campos[campo] = campos[campo] === v ? "" : v; telaTriagem(); } }, t))));
  const titulo = el("input", { class: "campo", id: "triagem-titulo", maxlength: 200, autocomplete: "off", oninput: () => { campos.titulo = titulo.value; },
    onkeydown: e => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); $("#triagem-guardar").click(); } } });
  titulo.value = campos.titulo;
  const area = el("select", { class: "campo", "aria-label": "Área", onchange: () => { campos.area = area.value; } }, el("option", { value: "" }, "Sem área"), ...areasEmUso().map(a => el("option", { value: a.slug }, a.titulo)));
  area.value = campos.area;
  const guardar = async () => {
    const [, , , frase] = DESTINOS[destino], para = destino, c = { ...campos };
    if (!c.titulo.trim() && para !== "archive") { titulo.focus(); recado("Dê um título antes de guardar"); return; }
    if (await agir(it.id, "triar", para === "archive" ? { destino: para }
      : { destino: para, titulo: c.titulo.trim(), area: c.area, ...(para === "task" && { prazo: c.prazo }) }, frase)) {
      conta[para] = (conta[para] ?? 0) + 1; mostrar();
      const elo = $("#recado .elo"); elo?.addEventListener("click", () => { conta[para]--; atualTriagem = it.id; campos = c; destino = para; }, { capture: true });
      $("#ultimo")?.replaceChildren(...$("#recado").childNodes);   // desfazer fica na linha do andamento, sem cobrir os campos
    }
  };
  const barra = el("i");
  barra.style.width = `${(posicao - 1) / total * 100}%`;
  // O título de uma captura longa é só o começo dela: o texto inteiro vem do arquivo.
  const lugarTexto = el("div", { class: "inteiro" }), n = numeroTela;
  if (it.titulo.endsWith("…")) pedir(`/api/item?id=${encodeURIComponent(it.id)}`)
    .then(d => { if (n === numeroTela || lugarTexto.isConnected) lugarTexto.replaceChildren(markdown(d.corpo, (_, r) => r ?? _)); }).catch(() => {});
  tela.replaceChildren(topo("Triagem"), el("div", { class: "rolagem" }, el("div", { class: "coluna larga triagem" },
    el("div", { class: "andamento-caixa decidir" }, el("div", { class: "ultimo" }, el("span", { class: "posicao" }, `${posicao} de ${total}`), el("span", { id: "ultimo", class: "ultimo", role: "status" })), el("div", { class: "andamento", "aria-hidden": "true" }, barra)),
    el("section", { class: "captura", "aria-label": "Captura" }, el("p", { class: "grande" }, it.titulo), lugarTexto, el("p", { class: "meta" }, `Capturada ${quando(it.dia)}`)),
    el("section", { class: "decidir" },
      el("div", { class: "rotulo" }, "O que isto é?", el("div", { class: "destinos", role: "group", "aria-label": "Destino" }, ...Object.entries(DESTINOS).map(([k, [t, ic]]) =>
        el("button", { class: "destino", type: "button", "aria-pressed": String(destino === k), onclick: () => { destino = k; telaTriagem(); } }, icone(ic), t)))),
      destino !== "archive" && el("label", { class: "rotulo", for: "triagem-titulo" }, "Título", titulo),
      destino === "task" && chips("Prazo", [[dados.hoje, "Hoje"], [isoMais(1), "Amanhã"], [segunda(), "Segunda"], [isoMais(14), "2 semanas"]], "prazo"),
      destino !== "archive" && el("label", { class: "rotulo" }, "Área", area),
      destino === "archive" && el("p", { class: "meta" }, "Sai da caixa de entrada, mas continua na busca")))),
    el("footer", { class: "base" }, el("div", { class: "coluna larga" },
      el("button", { class: "secundario", type: "button", onclick: () => { pulados.add(it.id); telaTriagem(); } }, "Pular"),
      el("button", { class: "primario", id: "triagem-guardar", type: "button", onclick: aoGravar(guardar) }, DESTINOS[destino][2]))));
}

// ---------------------------------------------------------------- captura

const janela = $("#captura"), texto = $("#captura-texto"), erroCaptura = $("#captura-erro"), salvar = $("#captura-guardar");
let gravando = false;
let tipoCaptura = "captura", prazoCaptura = "";
const TIPOS_CAPTURA = { captura: ["Captura", "Ideia, tarefa ou link, do jeito que vier", "Guardar"], tarefa: ["Tarefa", "O que precisa ser feito", "Criar tarefa"] };
function pintarCaptura() {
  const chip = (t, ativo, fazer) => el("button", { class: "chip", type: "button", "aria-pressed": String(ativo), onclick: () => { fazer(); pintarCaptura(); texto.focus(); } }, t);
  $("#captura-tipo").replaceChildren(...Object.entries(TIPOS_CAPTURA).map(([k, [t]]) => chip(t, k === tipoCaptura, () => { tipoCaptura = k; })));
  $("#captura-prazo").replaceChildren(...[["", "Sem prazo"], [dados.hoje, "Hoje"], [isoMais(1), "Amanhã"], [segunda(), "Segunda"]].map(([v, t]) => chip(t, v === prazoCaptura, () => { prazoCaptura = v; })));
  $("#captura-prazo").hidden = tipoCaptura !== "tarefa";
  $("#captura-rotulo").textContent = TIPOS_CAPTURA[tipoCaptura][1];
  salvar.textContent = TIPOS_CAPTURA[tipoCaptura][2];
}
function abrirCaptura(tipo) {
  if (!dados) return;
  if (!texto.value) { tipoCaptura = typeof tipo === "string" ? tipo : "captura"; prazoCaptura = ""; }
  pintarCaptura(); erroCaptura.hidden = true; if (!janela.open) janela.showModal(); texto.focus(); }
async function gravar() {
  if (gravando) return;
  const t = texto.value.trim();
  erroCaptura.hidden = true;
  if (!t) { erroCaptura.textContent = "Escreva algo antes de guardar"; erroCaptura.hidden = false; texto.focus(); return; }
  gravando = true; salvar.textContent = "Guardando";
  try {
    const tarefa = tipoCaptura === "tarefa";
    const { id } = await pedir(tarefa ? "/api/tarefa" : "/api/captura", { texto: t, ...(tarefa && { prazo: prazoCaptura }) });
    texto.value = ""; janela.close();
    limparBusca();                  // senão a captura nova ficaria fora da lista
    await atualizar();
    verCopia(); recado(tarefa ? "Tarefa criada" : "Guardado na caixa de entrada", id);
  } catch (e) {                     // o texto continua no campo
    erroCaptura.textContent = `Não foi guardado: ${e.message}`; erroCaptura.hidden = false;
  } finally { gravando = false; salvar.textContent = TIPOS_CAPTURA[tipoCaptura][2]; }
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
      guardarAchados(await pedir(`/api/busca?q=${encodeURIComponent(filtro.q)}`));
    }
    dados = d;
    porId = new Map(d.itens.map(i => [i.id, i]));
    // Não refaz a tela embaixo de quem está digitando a busca: só os dados dela.
    if (tela.dataset.tela === "pro" && modo === "pro") dadosDoMapa();
    const digitando = document.activeElement?.id === "busca", cursor = document.activeElement?.selectionStart;
    const escrevendo = document.activeElement?.id === "triagem-titulo" && naCaixa().some(i => i.id === atualTriagem);
    if (rota()[0] !== "ajustes" && !escrevendo || !tela.dataset.tela) mostrar();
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
// O aviso de cópia conta dias: basta olhar de vez em quando.
(async function cicloDaCopia() {
  const antes = copia?.avisar;
  await verCopia();
  if (dados && copia?.avisar !== antes && !rota()[0] && modo !== "pro" && document.activeElement?.id !== "busca") mostrar();
  setTimeout(cicloDaCopia, 600000);
})();
(async function ciclo() {
  if ((!document.hidden || !dados) && !gravandoAcao) await atualizar();
  setTimeout(ciclo, 4000);
})();
document.addEventListener("visibilitychange", () => { if (!document.hidden) atualizar(); });
