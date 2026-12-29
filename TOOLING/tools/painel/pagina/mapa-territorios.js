// Mapa em territórios: cada área da vida é uma região e os itens dela moram
// dentro. A área se lê pela posição e pelo nome, não por cor. O arranjo é
// calculado uma vez, sem animação, e é o mesmo a cada abertura.

const FOLGA = 40;
const MARGEM = 14;

function sorteio(texto) {           // número estável entre 0 e 1 para cada id
  let h = 2166136261;
  for (let i = 0; i < texto.length; i++) h = Math.imul(h ^ texto.charCodeAt(i), 16777619);
  h = Math.imul(h ^ (h >>> 15), 2246822507);
  return ((h ^ (h >>> 13)) >>> 0) / 4294967296;
}

export function arranjar(itens, ligacoes, areas, proporcao = 1.6) {
  const nomes = new Map(areas.map(a => [a.slug, a.titulo]));
  const grau = new Map();
  for (const l of ligacoes) for (const id of [l.de, l.para]) grau.set(id, (grau.get(id) ?? 0) + 1);

  const regioes = new Map(areas.map(a => [a.slug, { slug: a.slug, titulo: a.titulo, nos: [] }]));
  const nos = new Map();
  for (const it of itens) {
    const slug = nomes.has(it.area) ? it.area : "";
    if (!regioes.has(slug)) regioes.set(slug, { slug, titulo: "Sem área", nos: [] });
    const no = { it, raio: 3.5 + Math.min(6, Math.sqrt(grau.get(it.id) ?? 0) * 1.6) };
    regioes.get(slug).nos.push(no);
    nos.set(it.id, no);
  }

  // Territórios: do maior para o menor, cada um no lugar livre mais perto do centro.
  const postos = [];
  for (const r of [...regioes.values()].sort((a, b) => b.nos.length - a.nos.length || a.slug.localeCompare(b.slug))) {
    r.raio = 40 + 15 * Math.sqrt(r.nos.length);
    r.x = r.y = 0;
    let melhor = postos.length ? Infinity : 0;
    for (const p of postos) for (let k = 0; k < 48; k++) {
      const ang = k * Math.PI / 24, d = p.raio + r.raio + FOLGA;
      const x = p.x + Math.cos(ang) * d, y = p.y + Math.sin(ang) * d;
      const custo = Math.hypot(x / proporcao, y);     // segue o formato da tela
      if (custo < melhor && postos.every(q => Math.hypot(x - q.x, y - q.y) >= q.raio + r.raio + FOLGA - 1)) {
        melhor = custo; r.x = x; r.y = y;
      }
    }
    postos.push(r);
  }

  const elos = ligacoes.map(l => ({ a: nos.get(l.de), b: nos.get(l.para), tipo: l.tipo })).filter(e => e.a && e.b);
  for (const r of postos) assentar(r, elos.filter(e => r.nos.includes(e.a) && r.nos.includes(e.b)));
  return { regioes: postos, nos, elos };
}

function assentar(r, elos) {
  const limite = r.raio - MARGEM;
  for (const n of r.nos) {
    const ang = sorteio(n.it.id) * Math.PI * 2, d = Math.sqrt(sorteio(n.it.id + "d")) * limite;
    n.x = Math.cos(ang) * d; n.y = Math.sin(ang) * d;
  }
  const CASA = 30;
  for (let passo = 0; passo < 160; passo++) {
    for (const { a, b } of elos) {               // ligados se aproximam
      const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1;
      const f = (d - 34) / d * 0.05;
      a.x += dx * f; a.y += dy * f; b.x -= dx * f; b.y -= dy * f;
    }
    const grade = new Map();                     // vizinhos próximos se afastam
    for (const n of r.nos) {
      const k = Math.floor(n.x / CASA) + ":" + Math.floor(n.y / CASA);
      grade.has(k) ? grade.get(k).push(n) : grade.set(k, [n]);
    }
    for (const n of r.nos) {
      const cx = Math.floor(n.x / CASA), cy = Math.floor(n.y / CASA);
      for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++)
        for (const m of grade.get((cx + i) + ":" + (cy + j)) ?? []) {
          if (m === n) continue;
          const dx = n.x - m.x || 0.01, dy = n.y - m.y || 0.01, d = Math.hypot(dx, dy);
          if (d < CASA) { n.x += dx / d * (CASA - d) * 0.12; n.y += dy / d * (CASA - d) * 0.12; }
        }
    }
    for (const n of r.nos) {
      const d = Math.hypot(n.x, n.y);
      if (d > limite) { n.x *= limite / d; n.y *= limite / d; }
    }
  }
  for (const n of r.nos) { n.x += r.x; n.y += r.y; }
}

export class Mapa {
  constructor(caixa, { aoEscolher, aoFiltrarArea }) {
    this.aoEscolher = aoEscolher; this.aoFiltrarArea = aoFiltrarArea;
    this.tela = document.createElement("canvas");
    this.tela.tabIndex = 0;
    this.tela.setAttribute("role", "img");
    caixa.prepend(this.tela);
    this.c = this.tela.getContext("2d");
    this.vista = null; this.escolhido = null; this.passa = () => true; this.sobre = null;
    this.dedos = new Map();
    this.observador = new ResizeObserver(() => this.medir());
    this.observador.observe(this.tela);
    this.ouvir();
  }

  destruir() { this.observador.disconnect(); }

  dados(itens, ligacoes, areas) {
    this.fonte = [itens, ligacoes, areas];
    this.arranjo = arranjar(...this.fonte, this.proporcao());
    this.tela.setAttribute("aria-label",
      `Mapa com ${itens.length} itens em ${this.arranjo.regioes.length} territórios. A lista mostra os mesmos itens.`);
    if (this.vista) this.desenhar(); else this.enquadrar();
  }

  proporcao() {
    return this.largura ? Math.min(2.4, Math.max(0.5, this.largura / this.altura)) : 1.6;
  }

  mostrar({ passa, escolhido }) { this.passa = passa; this.escolhido = escolhido; this.desenhar(); }

  medir() {
    const { clientWidth: l, clientHeight: a } = this.tela;
    if (!l || !a) return;
    const mudou = this.largura && (Math.abs(l - this.largura) > 40);
    const dpr = window.devicePixelRatio || 1;
    this.largura = l; this.altura = a;
    this.tela.width = l * dpr; this.tela.height = a * dpr;
    this.c.setTransform(dpr, 0, 0, dpr, 0, 0);
    if (this.arranjo && (!this.vista || (mudou && !this.mexeu))) {
      this.arranjo = arranjar(...this.fonte, this.proporcao());
      this.enquadrar();
    } else this.desenhar();
  }

  enquadrar() {
    if (!this.largura || !this.arranjo) return;
    this.mexeu = false;
    const r = this.arranjo.regioes;
    const x0 = Math.min(...r.map(p => p.x - p.raio), 0), x1 = Math.max(...r.map(p => p.x + p.raio), 1);
    const y0 = Math.min(...r.map(p => p.y - p.raio - 28), 0), y1 = Math.max(...r.map(p => p.y + p.raio), 1);
    const k = Math.min((this.largura - 48) / (x1 - x0), (this.altura - 96) / (y1 - y0), 2);
    this.vista = { k: Math.max(k, 0.05), x: (x0 + x1) / 2, y: (y0 + y1) / 2 };
    this.desenhar();
  }

  zoom(fator, px = this.largura / 2, py = this.altura / 2) {
    if (!this.vista) return;
    const v = this.vista, antes = this.noMundo(px, py);
    v.k = Math.min(8, Math.max(0.05, v.k * fator));
    const depois = this.noMundo(px, py);
    v.x += antes.x - depois.x; v.y += antes.y - depois.y;
    this.mexeu = true;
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
    for (const n of this.arranjo.nos.values()) {
      const d = Math.hypot(n.x - p.x, n.y - p.y) - n.raio;
      if (d < perto && this.passa(n.it)) { perto = d; melhor = n; }
    }
    return melhor;
  }

  acharArea(px, py) {
    return this.arranjo?.regioes.find(r => r.caixa && px >= r.caixa[0] && px <= r.caixa[2]
      && py >= r.caixa[1] && py <= r.caixa[3]);
  }

  desenhar() {
    if (this.pendente) return;
    this.pendente = requestAnimationFrame(() => { this.pendente = 0; this.pintar(); });
  }

  pintar() {
    const { c, vista: v, arranjo } = this;
    if (!v || !arranjo || !this.largura) return;
    const estilo = getComputedStyle(document.documentElement);
    const cor = n => estilo.getPropertyValue("--" + n).trim();
    const X = x => (x - v.x) * v.k + this.largura / 2, Y = y => (y - v.y) * v.k + this.altura / 2;
    const fonte = getComputedStyle(this.tela).fontFamily;
    c.clearRect(0, 0, this.largura, this.altura);

    for (const r of arranjo.regioes) {
      c.beginPath(); c.arc(X(r.x), Y(r.y), r.raio * v.k, 0, 7);
      c.fillStyle = cor("surface"); c.fill();
      c.strokeStyle = cor("border"); c.lineWidth = 1; c.stroke();
    }

    const escolhido = arranjo.nos.get(this.escolhido);
    const vizinhos = new Set();
    c.lineWidth = 1; c.strokeStyle = cor(arranjo.elos.length > 600 ? "border" : "border-strong");   // muitas linhas viram borrão
    c.beginPath();
    for (const e of arranjo.elos) {
      if (escolhido && (e.a === escolhido || e.b === escolhido)) { vizinhos.add(e.a === escolhido ? e.b : e.a); continue; }
      if (!this.passa(e.a.it) || !this.passa(e.b.it)) continue;
      c.moveTo(X(e.a.x), Y(e.a.y)); c.lineTo(X(e.b.x), Y(e.b.y));
    }
    c.stroke();
    if (escolhido) {
      c.strokeStyle = cor("accent"); c.lineWidth = 1.5; c.beginPath();
      for (const n of vizinhos) { c.moveTo(X(escolhido.x), Y(escolhido.y)); c.lineTo(X(n.x), Y(n.y)); }
      c.stroke();
    }

    const escala = Math.min(1.8, Math.max(0.55, v.k));
    for (const n of arranjo.nos.values()) {
      const passa = this.passa(n.it) || vizinhos.has(n);
      c.beginPath(); c.arc(X(n.x), Y(n.y), n.raio * escala, 0, 7);
      if (n === escolhido) c.fillStyle = cor("accent");
      else if (!passa) c.fillStyle = cor("border");
      else if (n.it.grupo) c.fillStyle = cor("text");
      else c.fillStyle = n.it.parado || n.it.arquivado ? cor("border-strong") : cor("text-2");
      c.fill();
      if (n === this.sobre && n !== escolhido) { c.strokeStyle = cor("accent"); c.lineWidth = 2; c.stroke(); }
    }

    // Nomes: territórios sempre; itens só quando há espaço, sem sobrepor.
    c.textAlign = "center"; c.textBaseline = "alphabetic";
    const ocupado = [];
    const escrever = (texto, x, y, tamanho, tinta, sempre) => {
      c.font = `${tamanho === 13 ? 500 : 400} ${tamanho}px ${fonte}`;
      const curto = texto.length > 36 ? texto.slice(0, 35).trimEnd() + "…" : texto;
      const l = c.measureText(curto).width / 2 + 4, caixa = [x - l, y - tamanho - 2, x + l, y + 5];
      if (x + l < 0 || x - l > this.largura || y < 0 || y - tamanho > this.altura) return null;
      if (!sempre && ocupado.some(o => caixa[0] < o[2] && caixa[2] > o[0] && caixa[1] < o[3] && caixa[3] > o[1])) return null;
      ocupado.push(caixa);
      c.lineWidth = 4; c.lineJoin = "round"; c.strokeStyle = cor("bg"); c.strokeText(curto, x, y);
      c.fillStyle = tinta; c.fillText(curto, x, y);
      return caixa;
    };
    const nome = (n, sempre) => escrever(n.it.titulo, X(n.x), Y(n.y) - n.raio * escala - 6, 12, cor("text"), sempre);
    if (escolhido) nome(escolhido, true);
    if (this.sobre && this.sobre !== escolhido) nome(this.sobre, true);
    for (const r of arranjo.regioes) {
      const texto = `${r.titulo} · ${r.nos.length}`;
      r.caixa = escrever(texto, X(r.x), Y(r.y - r.raio) - 8, 13, cor("text"));
    }
    for (const n of vizinhos) nome(n);
    if (v.k > 1.5) for (const n of arranjo.nos.values()) if (this.passa(n.it) && n !== escolhido && n !== this.sobre) nome(n);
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
        if (n !== this.sobre) { this.sobre = n; this.desenhar(); }
        t.style.cursor = n || this.acharArea(...p) ? "pointer" : "";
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
      const p = onde(e), n = this.achar(...p);
      if (n) return this.aoEscolher(n.it.id);
      const area = this.acharArea(...p);
      if (area) this.aoFiltrarArea(area.slug);
    });
    t.addEventListener("pointercancel", e => this.dedos.delete(e.pointerId));
    t.addEventListener("pointerleave", () => { if (this.sobre) { this.sobre = null; this.desenhar(); } });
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
