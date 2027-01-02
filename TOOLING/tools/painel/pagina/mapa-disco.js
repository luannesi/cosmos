// Mapa em disco: cada área da vida é uma fatia, e quanto mais perto do centro,
// mais recente o último movimento. A área se lê pela posição e pelo nome; a cor
// diz só a situação. O arranjo é calculado uma vez, sem animação, e é o mesmo
// a cada abertura.

const VOLTA = Math.PI * 2;
const FAIXAS = [[7, "7 dias"], [30, "30 dias"], [90, "90 dias"], [Infinity, "antes"]];
const VAO = 0.035;                  // entre fatias
const ABERTURA = 0.2;               // no alto, onde ficam os nomes das faixas
export const URGENTE = ["atrasado", "hoje", "aprovacao", "proposta"];
const COR = { atrasado: "danger", hoje: "warning", aprovacao: "warning", proposta: "warning" };
const MUITOS = 600, PERTO = 1.8, SOLTOS = 8;      // acima disto, com o disco longe, os itens viram contagem por área e período
const PASSO = 17, FILEIRA = 14;     // espaço de um item, no arco e no raio

// Divide a volta entre as fatias: proporcional ao tamanho, com um mínimo legível.
function repartir(tamanhos, volta) {
  const minimo = Math.min(0.34, volta / tamanhos.length * 0.7);
  const total = tamanhos.reduce((s, n) => s + n, 0) || 1;
  const pequenas = tamanhos.map(n => volta * n / total < minimo);
  const sobra = volta - minimo * pequenas.filter(Boolean).length;
  const grandes = tamanhos.reduce((s, n, i) => s + (pequenas[i] ? 0 : n), 0) || 1;
  return tamanhos.map((n, i) => pequenas[i] ? minimo : sobra * n / grandes);
}

// Quantas fileiras n itens pedem numa fatia entre dois raios; 0 se não cabem.
function fileiras(n, angulo, dentro, fora) {
  const maximo = Math.max(1, Math.floor((fora - dentro) / FILEIRA));
  for (let f = 1; f <= maximo; f++) {
    let cabem = 0;
    for (let j = 0; j < f; j++) cabem += lugares(angulo, dentro + (fora - dentro) * (j + 0.5) / f);
    if (cabem >= n) return f;
  }
  return 0;
}
const lugares = (angulo, raio) => Math.max(1, Math.floor(angulo * raio / PASSO));

export function arranjar(itens, ligacoes, areas, hoje) {
  const meioDia = iso => Date.parse(iso + "T12:00:00Z");
  const fatias = new Map([...areas.map(a => [a.slug, a.titulo]), ["", "Sem área"]]
    .map(([slug, titulo]) => [slug, { slug, titulo, nos: [], total: 0 }]));
  const nos = new Map();
  for (const it of itens) {
    const dias = it.dia ? Math.max(0, Math.round((meioDia(hoje) - meioDia(it.dia)) / 86400000)) : Infinity;
    const no = { it, dias, faixa: FAIXAS.findIndex(([ate]) => dias <= ate) };
    (fatias.get(it.area) ?? fatias.get("")).nos.push(no);
    for (const slug of it.areas.length ? it.areas : [""]) if (fatias.has(slug)) fatias.get(slug).total++;
    nos.set(it.id, no);
  }
  const usadas = [...fatias.values()].filter(f => f.nos.length);
  const angulos = repartir(usadas.map(f => f.nos.length), VOLTA - ABERTURA - VAO * Math.max(0, usadas.length - 1));
  let cursor = -Math.PI / 2 + ABERTURA / 2 - (angulos[0] ?? 0) / 2;
  usadas.forEach((f, i) => { f.de = cursor; f.ate = cursor + angulos[i]; cursor = f.ate + VAO; });

  // A faixa com mais itens fica mais larga. O disco cresce até todos caberem.
  const peso = FAIXAS.map((_, b) => 0.07 + 0.72 * [...nos.values()].filter(n => n.faixa === b).length / (nos.size || 1));
  let raio = 260, bordas, cabe = false;
  while (!cabe) {
    const miolo = Math.max(Math.min(70, raio * 0.26), raio * 0.2);
    let soma = 0;
    bordas = [miolo, ...peso.map(p => { soma += p; return Math.sqrt(miolo ** 2 + (raio ** 2 - miolo ** 2) * soma); })];
    cabe = usadas.every(f => FAIXAS.every((_, b) => {
      const n = f.nos.filter(x => x.faixa === b).length;
      return !n || fileiras(n, f.ate - f.de - 0.06, bordas[b], bordas[b + 1]);
    }));
    if (!cabe) raio *= 1.12;
  }

  for (const f of usadas) for (let b = 0; b < FAIXAS.length; b++) {
    const lista = f.nos.filter(n => n.faixa === b).sort((x, y) => x.dias - y.dias || (x.it.id < y.it.id ? -1 : 1));
    if (!lista.length) continue;
    const angulo = f.ate - f.de - 0.06, dentro = bordas[b], fora = bordas[b + 1];
    const total = fileiras(lista.length, angulo, dentro, fora);
    for (let j = 0, u = 0; j < total && u < lista.length; j++) {
      const r = dentro + (fora - dentro) * (j + 0.5) / total, falta = lista.length - u;
      const depois = Array.from({ length: total - j - 1 }, (_, k) => lugares(angulo, dentro + (fora - dentro) * (j + k + 1.5) / total));
      const nesta = Math.min(lugares(angulo, r), Math.max(Math.ceil(falta / (total - j)), falta - depois.reduce((s, n) => s + n, 0)));
      for (let k = 0; k < nesta; k++, u++) {
        const a = f.de + 0.03 + angulo * (k + 0.5) / nesta;
        Object.assign(lista[u], { r, a, x: r * Math.cos(a), y: r * Math.sin(a) });
      }
    }
  }
  const elos = ligacoes.map(l => ({ a: nos.get(l.de), b: nos.get(l.para) })).filter(e => e.a && e.b);
  return { fatias: usadas, nos, elos, raio, bordas };
}

export class Mapa {
  constructor(caixa, { aoEscolher, aoFiltrarArea, aoCentro, aoAgrupar }) {
    this.aoAgrupar = aoAgrupar;
    this.aoEscolher = aoEscolher; this.aoFiltrarArea = aoFiltrarArea; this.aoCentro = aoCentro;
    this.tela = document.createElement("canvas");
    this.tela.tabIndex = 0;
    this.tela.setAttribute("role", "img");
    caixa.prepend(this.tela);
    this.c = this.tela.getContext("2d");
    this.vista = null; this.escolhido = null; this.area = null; this.passa = () => true; this.sobre = null;
    this.dedos = new Map();
    this.observador = new ResizeObserver(() => this.medir());
    this.observador.observe(this.tela);
    this.ouvir();
  }

  destruir() { this.observador.disconnect(); }

  dados(itens, ligacoes, areas, hoje, paraHoje) {
    this.arranjo = arranjar(itens, ligacoes, areas, hoje);
    this.paraHoje = paraHoje;
    this.contar();
    this.tela.setAttribute("aria-label",
      `Mapa com ${itens.length} itens em ${this.arranjo.fatias.length} fatias, uma por área. A lista mostra os mesmos itens.`);
    if (this.vista && this.mexeu) this.desenhar(); else this.enquadrar();
  }

  mostrar({ passa, escolhido, area = null }) {
    this.passa = passa; this.escolhido = escolhido; this.area = area;
    this.contar();
    this.desenhar();
  }

  // Quantos itens que passam no filtro há em cada pedaço do disco.
  contar() {
    this.celulas = new Map(); this.total = 0;
    for (const n of this.arranjo?.nos.values() ?? []) if (this.passa(n.it)) {
      const f = this.arranjo.fatias.find(x => n.a >= x.de && n.a <= x.ate), chave = f.slug + "/" + n.faixa;
      const c = this.celulas.get(chave) ?? { f, b: n.faixa, n: 0, urgentes: [] };
      c.n++; n.celula = c;
      if (URGENTE.includes(n.it.grupo)) c.urgentes.push(n);
      this.total++; this.celulas.set(chave, c);
    }
  }

  // O que pede atenção continua à vista; se for muito num lugar só, entra na contagem, com a cor dela.
  solto(n) { return URGENTE.includes(n.it.grupo) && n.celula?.urgentes.length <= SOLTOS; }

  get agrupado() { return this.total > MUITOS && this.vista.k < this.inteiro * PERTO; }

  medir() {
    const { clientWidth: l, clientHeight: a } = this.tela;
    if (!l || !a) return;
    const dpr = window.devicePixelRatio || 1;
    this.largura = l; this.altura = a;
    this.tela.width = l * dpr; this.tela.height = a * dpr;
    this.c.setTransform(dpr, 0, 0, dpr, 0, 0);
    if (this.arranjo && (!this.vista || !this.mexeu)) this.enquadrar();
    else this.desenhar();
  }

  enquadrar() {
    if (!this.largura || !this.arranjo) return;
    this.mexeu = false;
    const livre = Math.min(this.largura, this.altura) / 2 - 28;
    this.inteiro = Math.max(livre, 40) / this.arranjo.raio;
    this.vista = { k: this.inteiro, x: 0, y: 0 };
    this.tela.style.touchAction = "pan-y";       // no celular, o dedo ainda rola a página
    this.desenhar();
  }

  zoom(fator, px = this.largura / 2, py = this.altura / 2) {
    if (!this.vista) return;
    const v = this.vista, antes = this.noMundo(px, py);
    v.k = Math.min(this.inteiro * 12, Math.max(this.inteiro * 0.8, v.k * fator));
    const depois = this.noMundo(px, py);
    v.x += antes.x - depois.x; v.y += antes.y - depois.y;
    this.mexeu = true;
    this.tela.style.touchAction = "none";        // aproximado, o dedo move o mapa
    this.desenhar();
  }

  noMundo(px, py) {
    const v = this.vista;
    return { x: (px - this.largura / 2) / v.k + v.x, y: (py - this.altura / 2) / v.k + v.y };
  }

  achar(px, py) {
    if (!this.arranjo || !this.vista) return null;
    const p = this.noMundo(px, py);
    let melhor = null, perto = 14 / this.vista.k;
    const juntos = this.agrupado;
    for (const n of this.arranjo.nos.values()) {
      if (juntos && !this.solto(n) && n.it.id !== this.escolhido) continue;
      const d = Math.hypot(n.x - p.x, n.y - p.y);
      if (d < perto && (this.passa(n.it) || n.it.id === this.escolhido)) { perto = d; melhor = n; }
    }
    return melhor;
  }

  // A fatia sob o ponto, até um pouco além da borda, onde fica o nome.
  acharArea(px, py) {
    if (!this.arranjo || !this.vista) return null;
    const p = this.noMundo(px, py), r = Math.hypot(p.x, p.y);
    if (r < this.arranjo.bordas[0] || r > this.arranjo.raio + 26 / this.vista.k) return null;
    const a = Math.atan2(p.y, p.x);
    return this.arranjo.fatias.find(f => (a - f.de + VOLTA * 2) % VOLTA <= f.ate - f.de);
  }

  noCentro(px, py) {
    const p = this.noMundo(px, py);
    return Math.hypot(p.x, p.y) < this.arranjo.bordas[0];
  }

  desenhar() {
    if (this.pendente) return;
    this.pendente = requestAnimationFrame(() => { this.pendente = 0; this.pintar(); });
  }

  pintar() {
    if (this.vista && this.arranjo) this.aoAgrupar?.(this.agrupado);
    const { c, vista: v, arranjo } = this;
    if (!v || !arranjo || !this.largura) return;
    const estilo = getComputedStyle(document.documentElement);
    const cores = {}, cor = n => cores[n] ??= estilo.getPropertyValue("--" + n).trim();
    const X = x => (x - v.x) * v.k + this.largura / 2, Y = y => (y - v.y) * v.k + this.altura / 2;
    const cx = X(0), cy = Y(0), fonte = getComputedStyle(this.tela).fontFamily;
    const { raio, bordas } = arranjo, R = raio * v.k, miolo = bordas[0] * v.k;
    c.clearRect(0, 0, this.largura, this.altura);
    const arco = (r, de, ate) => { c.beginPath(); c.arc(cx, cy, r, de, ate); };

    arco(R, 0, VOLTA); c.fillStyle = cor("surface"); c.fill();
    const acesa = arranjo.fatias.find(f => f.slug === this.area) ?? null, sob = this.sobreArea;
    for (const f of new Set([acesa, sob])) if (f) {
      c.beginPath(); c.arc(cx, cy, R, f.de, f.ate); c.arc(cx, cy, miolo, f.ate, f.de, true); c.closePath();
      c.fillStyle = cor(f === acesa ? "accent-tint" : "surface-2"); c.fill();
    }
    c.lineWidth = 1; c.strokeStyle = cor("border");
    for (const b of bordas) { arco(b * v.k, 0, VOLTA); c.stroke(); }
    c.lineCap = "round";
    for (const f of arranjo.fatias) {
      arco(R, f.de, f.ate);
      c.lineWidth = f === acesa ? 4 : 3; c.strokeStyle = cor(f === acesa ? "accent" : "border-strong"); c.stroke();
    }

    // Ligações só do item escolhido: todas de uma vez viram borrão.
    const escolhido = arranjo.nos.get(this.escolhido), vizinhos = new Set();
    if (escolhido) for (const e of arranjo.elos) {
      if (e.a === escolhido) vizinhos.add(e.b); else if (e.b === escolhido) vizinhos.add(e.a);
    }

    const t = Math.min(2, Math.max(0.62, v.k));
    const marca = n => {
      const { it } = n, x = X(n.x), y = Y(n.y), papel = COR[it.grupo] ?? (it.grupo ? "accent" : it.parado || it.arquivado ? "border-strong" : "text-2");
      c.strokeStyle = c.fillStyle = cor(papel);
      if (it.grupo === "atrasado") {
        const l = 7 * t;
        c.beginPath(); c.moveTo(x, y - l); c.lineTo(x + l, y + l * 0.8); c.lineTo(x - l, y + l * 0.8); c.closePath(); c.fill();
      } else if (["hoje", "aprovacao", "proposta"].includes(it.grupo)) {
        const l = 7 * t;
        c.beginPath(); c.moveTo(x, y - l); c.lineTo(x + l, y); c.lineTo(x, y + l); c.lineTo(x - l, y); c.closePath(); c.fill();
      } else if (it.tipo === "project") {
        c.beginPath(); c.arc(x, y, 5.5 * t, 0, VOLTA); c.fillStyle = cor("surface"); c.fill(); c.lineWidth = 2; c.stroke();
      } else if (it.tipo === "person") {
        c.beginPath(); c.arc(x, y, 4 * t, 0, VOLTA); c.fill();
      } else {
        const meio = 4.5 * t / (n.r * v.k);
        arco(n.r * v.k, n.a - meio, n.a + meio); c.lineWidth = (it.grupo ? 5 : 2.5) * t; c.stroke();
      }
    };
    const fora = n => !(escolhido ? n === escolhido || vizinhos.has(n) : this.passa(n.it));
    const juntos = this.agrupado, solto = n => !juntos || n === escolhido || vizinhos.has(n) || this.solto(n);
    if (juntos) this.agrupar(cx, cy, fonte, cor);
    c.globalAlpha = 0.16;
    if (!juntos) for (const n of arranjo.nos.values()) if (fora(n)) marca(n);
    c.globalAlpha = 1;
    if (escolhido) {
      c.strokeStyle = cor("accent"); c.lineWidth = 1.5; c.beginPath();
      for (const n of vizinhos) {
        c.moveTo(X(escolhido.x), Y(escolhido.y));
        c.quadraticCurveTo(X((escolhido.x + n.x) * 0.4), Y((escolhido.y + n.y) * 0.4), X(n.x), Y(n.y));
      }
      c.stroke();
    }
    for (const n of arranjo.nos.values()) if (!fora(n) && solto(n)) marca(n);
    for (const n of new Set([escolhido, this.sobre])) if (n) {
      c.beginPath(); c.arc(X(n.x), Y(n.y), 12 * t, 0, VOLTA); c.strokeStyle = cor(n === escolhido ? "accent" : "text"); c.lineWidth = 2; c.stroke();
    }

    // Centro: o que pede a pessoa hoje.
    c.textAlign = "center"; c.textBaseline = "alphabetic"; c.fillStyle = cor("text");
    const grande = miolo > 52 ? 44 : 24;
    c.font = `500 ${grande}px ${fonte}`; c.fillText(String(this.paraHoje), cx, cy + grande * 0.2);
    c.font = `400 13px ${fonte}`; c.fillStyle = cor("text-2"); c.fillText("para hoje", cx, cy + grande * 0.2 + 20);

    for (const f of arranjo.fatias) this.curvar(f, R, cx, cy, fonte, cor(f === acesa ? "text" : "text-2"));
    const escrever = (texto, x, y, tinta) => {
      const curto = texto.length > 36 ? texto.slice(0, 35).trimEnd() + "…" : texto;
      c.font = `400 13px ${fonte}`;
      const l = c.measureText(curto).width / 2 + 4;
      const px = Math.min(Math.max(x, l), Math.max(this.largura - l, l));
      c.lineWidth = 5; c.lineJoin = "round"; c.strokeStyle = cor("surface"); c.strokeText(curto, px, y);
      c.fillStyle = tinta; c.fillText(curto, px, y);
    };
    // Os nomes das faixas cabem na abertura do alto, quando há espaço para eles.
    if (R > 210) {
      const a = arranjo.fatias.length ? arranjo.fatias[0].de - (ABERTURA + VAO) / 2 : -Math.PI / 2;
      FAIXAS.forEach(([, nome], b) => {
        if ((bordas[b + 1] - bordas[b]) * v.k < 18) return;
        const r = (bordas[b] + bordas[b + 1]) / 2 * v.k;
        escrever(nome, cx + r * Math.cos(a), cy + r * Math.sin(a) + 4, cor("text-2"));
      });
    }
    const nome = n => escrever(n.it.titulo, X(n.x), Y(n.y) - 18 * t, cor("text"));
    if (escolhido) nome(escolhido);
    if (this.sobre && this.sobre !== escolhido) nome(this.sobre);
  }

  // De longe, com itens demais: mais escuro é mais cheio, e o número diz quantos.
  agrupar(cx, cy, fonte, cor) {
    const { c, vista: v, arranjo } = this, maior = Math.max(...[...this.celulas.values()].map(x => x.n));
    c.textAlign = "center"; c.textBaseline = "middle"; c.font = `400 13px ${fonte}`;
    for (const { f, b, n, urgentes } of this.celulas.values()) {
      const dentro = arranjo.bordas[b] * v.k + 1, fora = arranjo.bordas[b + 1] * v.k - 1;
      c.beginPath(); c.arc(cx, cy, fora, f.de, f.ate); c.arc(cx, cy, dentro, f.ate, f.de, true); c.closePath();
      c.globalAlpha = 0.06 + 0.24 * Math.sqrt(n / maior); c.fillStyle = cor("text-2"); c.fill(); c.globalAlpha = 1;
      const meio = (dentro + fora) / 2, a = (f.de + f.ate) / 2, texto = String(n);
      if (fora - dentro < 18 || (f.ate - f.de) * meio < c.measureText(texto).width + 8) continue;
      const x = cx + meio * Math.cos(a), y = cy + meio * Math.sin(a);
      const escrever = (s, y, tinta) => {
        c.lineWidth = 4; c.lineJoin = "round"; c.strokeStyle = cor("surface"); c.strokeText(s, x, y);
        c.fillStyle = cor(tinta); c.fillText(s, x, y);
      };
      const atrasado = urgentes.some(u => u.it.grupo === "atrasado"), varios = urgentes.length > SOLTOS;
      if (varios && fora - dentro > 34) {
        escrever(texto, y - 8, "text");
        escrever(`${atrasado ? "▲" : "◆"} ${urgentes.length}`, y + 8, atrasado ? "danger" : "warning");
      } else escrever(varios ? `${atrasado ? "▲" : "◆"} ${n}` : texto, y, varios ? atrasado ? "danger" : "warning" : "text");
    }
  }

  // Nome da área acompanhando a borda; na metade de baixo, virado para continuar legível.
  curvar(f, R, cx, cy, fonte, tinta) {
    const { c } = this, meio = (f.de + f.ate) / 2, abaixo = Math.sin(meio) > 0;
    const raio = R + (abaixo ? 19 : 9), espaco = (f.ate - f.de) * raio;
    c.font = `400 13px ${fonte}`; c.fillStyle = tinta; c.textAlign = "center";
    const largura = s => c.measureText(s).width;
    let texto = `${f.titulo} ${f.total}`;
    if (largura(texto) > espaco) texto = f.titulo;
    if (largura(texto) > espaco) {
      while (texto.length > 1 && largura(texto + "…") > espaco) texto = texto.slice(0, -1);
      texto = texto.trimEnd() + "…";
    }
    const sentido = abaixo ? -1 : 1;
    let a = meio - sentido * largura(texto) / 2 / raio, antes = 0;
    for (let i = 1; i <= texto.length; i++) {
      const ate = largura(texto.slice(0, i)), aqui = a + sentido * (antes + ate) / 2 / raio;
      c.save();
      c.translate(cx + raio * Math.cos(aqui), cy + raio * Math.sin(aqui));
      c.rotate(aqui + sentido * Math.PI / 2);
      c.fillText(texto[i - 1], 0, 0);
      c.restore();
      antes = ate;
    }
  }

  ouvir() {
    const t = this.tela;
    const onde = e => { const r = t.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    t.addEventListener("pointerdown", e => {
      t.setPointerCapture(e.pointerId);
      this.dedos.set(e.pointerId, onde(e));
      this.andou = this.dedos.size > 1 ? 99 : 0;
    });
    t.addEventListener("pointermove", e => {
      const p = onde(e), antes = this.dedos.get(e.pointerId);
      if (!this.vista) return;
      if (!antes) {
        const n = this.achar(...p);
        const area = n ? null : this.acharArea(...p);
        if (n !== this.sobre || area !== this.sobreArea) { this.sobre = n; this.sobreArea = area; this.desenhar(); }
        t.style.cursor = n || area || this.noCentro(...p) ? "pointer" : "";
        return;
      }
      if (this.dedos.size === 2) {               // pinça
        const outro = [...this.dedos].find(([id]) => id !== e.pointerId)[1];
        const de = Math.hypot(antes[0] - outro[0], antes[1] - outro[1]) || 1;
        this.zoom(Math.hypot(p[0] - outro[0], p[1] - outro[1]) / de, (p[0] + outro[0]) / 2, (p[1] + outro[1]) / 2);
      } else {
        this.andou += Math.hypot(p[0] - antes[0], p[1] - antes[1]);
        if (this.andou > 5) {
          this.vista.x -= (p[0] - antes[0]) / this.vista.k; this.vista.y -= (p[1] - antes[1]) / this.vista.k;
          this.mexeu = true; this.desenhar();
        }
      }
      this.dedos.set(e.pointerId, p);
    });
    t.addEventListener("pointerup", e => {
      this.dedos.delete(e.pointerId);
      if (this.andou > 5 || this.dedos.size) return;
      const p = onde(e);
      // Com o disco inteiro na tela, o dedo é maior que um item: escolhe a área.
      const n = e.pointerType === "touch" && this.vista.k < this.inteiro * 1.5 ? null : this.achar(...p);
      if (n) return this.aoEscolher(n.it.id);
      const area = this.acharArea(...p);
      if (area) this.aoFiltrarArea(area.slug);
      else if (this.noCentro(...p)) this.aoCentro();
    });
    t.addEventListener("pointercancel", e => this.dedos.delete(e.pointerId));
    t.addEventListener("pointerleave", () => { if (this.sobre || this.sobreArea) { this.sobre = this.sobreArea = null; this.desenhar(); } });
    t.addEventListener("wheel", e => {
      e.preventDefault();
      const linhas = e.deltaMode === 1 ? 16 : 1;
      this.zoom(Math.exp(-Math.max(-120, Math.min(120, e.deltaY * linhas)) * 0.002), ...onde(e));
    }, { passive: false });
    t.addEventListener("keydown", e => {
      const passo = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
      if (passo && this.vista) {
        this.vista.x += passo[0] * 60 / this.vista.k; this.vista.y += passo[1] * 60 / this.vista.k;
        this.mexeu = true; this.desenhar();
      } else if (e.key === "+" || e.key === "=") this.zoom(1.3);
      else if (e.key === "-") this.zoom(1 / 1.3);
      else if (e.key === "0") this.enquadrar();
      else return;
      e.preventDefault();
    });
  }
}
