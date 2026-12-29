// Markdown das notas para elementos da página. Nada passa por innerHTML: o texto
// pode ter vindo de fora (inbox), então HTML dentro dele aparece como texto.
// Imagem não é carregada, porque buscar uma imagem remota avisaria o dono dela.

const EM_LINHA = new RegExp([
  "`([^`]+)`",
  "\\[\\[([A-Z]{2,4}-\\d{8}-[A-Z2-9]{6})(?:--[^\\]|]*)?(?:\\|([^\\]]*))?\\]\\]",
  "!?\\[([^\\]]*)\\]\\((https?:\\/\\/[^\\s)]+)\\)",
  "(https?:\\/\\/[^\\s<>\"]+[^\\s<>\".,;:!?)])",
  "\\*\\*(.+?)\\*\\*",
  "\\*([^*\\s](?:[^*]*[^*\\s])?)\\*",
].join("|"), "g");

function criar(tag, ...filhos) {
  const e = document.createElement(tag);
  e.append(...filhos);
  return e;
}

function externo(url, texto) {
  const a = criar("a", texto);
  a.href = url; a.target = "_blank"; a.rel = "noopener noreferrer";
  return a;
}

function emLinha(alvo, texto, elo) {
  let fim = 0;
  for (const m of texto.matchAll(EM_LINHA)) {
    alvo.append(texto.slice(fim, m.index));
    const [, codigo, id, rotulo, nome, url, solto, forte, italico] = m;
    if (codigo) alvo.append(criar("code", codigo));
    else if (id) alvo.append(elo(id, rotulo));
    else if (url) alvo.append(externo(url, nome || url));
    else if (solto) alvo.append(externo(solto, solto));
    else if (forte) alvo.append(emLinha(criar("strong"), forte, elo));
    else alvo.append(emLinha(criar("em"), italico, elo));
    fim = m.index + m[0].length;
  }
  alvo.append(texto.slice(fim));
  return alvo;
}

const ITEM = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/;
const ESPECIAL = /^(#{1,6}\s|>|```|\s*([-*+]|\d+[.)])\s)/;

export function markdown(texto, elo) {
  const raiz = criar("div");
  raiz.className = "corpo";
  const linhas = texto.replace(/\r\n?/g, "\n").split("\n");
  for (let i = 0; i < linhas.length;) {
    const l = linhas[i];
    if (!l.trim()) { i++; continue; }
    if (l.startsWith("```")) {
      const bloco = [];
      for (i++; i < linhas.length && !linhas[i].startsWith("```"); i++) bloco.push(linhas[i]);
      i++;
      raiz.append(criar("pre", criar("code", bloco.join("\n"))));
      continue;
    }
    const titulo = l.match(/^(#{1,6})\s+(.*)$/);
    if (titulo) {
      raiz.append(emLinha(criar(titulo[1].length < 3 ? "h2" : "h3"), titulo[2], elo));
      i++; continue;
    }
    if (l.startsWith(">")) {
      const citado = [];
      for (; i < linhas.length && linhas[i].startsWith(">"); i++) citado.push(linhas[i].replace(/^>\s?/, ""));
      raiz.append(emLinha(criar("blockquote"), citado.join(" "), elo));
      continue;
    }
    if (ITEM.test(l)) {
      // O recuo decide o nível; a pilha guarda as listas abertas.
      const pilha = [];
      for (let m; i < linhas.length && (m = linhas[i].match(ITEM)); i++) {
        const recuo = m[1].length;
        while (pilha.length > 1 && recuo < pilha.at(-1).recuo) pilha.pop();
        if (!pilha.length || recuo > pilha.at(-1).recuo) {
          const lista = criar(/\d/.test(m[2]) ? "ol" : "ul");
          (pilha.at(-1)?.lista.lastElementChild ?? raiz).append(lista);
          pilha.push({ recuo, lista });
        }
        const li = criar("li");
        const caixa = m[3].match(/^\[([ xX])\]\s+(.*)$/);
        if (caixa) {
          const c = criar("input");
          c.type = "checkbox"; c.disabled = true; c.checked = caixa[1] !== " ";
          li.append(c, " ");
        }
        pilha.at(-1).lista.append(emLinha(li, caixa ? caixa[2] : m[3], elo));
      }
      continue;
    }
    const paragrafo = [l.trim()];
    for (i++; i < linhas.length && linhas[i].trim() && !ESPECIAL.test(linhas[i]); i++) paragrafo.push(linhas[i].trim());
    raiz.append(emLinha(criar("p"), paragrafo.join(" "), elo));
  }
  return raiz;
}
