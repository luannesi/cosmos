const $ = s => document.querySelector(s);
document.documentElement.dataset.mode = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";

$("#entrar").addEventListener("submit", async e => {
  e.preventDefault();
  const erro = $("#erro"), botao = $("#entrar button");
  erro.hidden = true; botao.disabled = true;
  try {
    const r = await fetch("/api/entrar", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ codigo: $("#codigo").value, nome: $("#nome").value }) });
    if (r.ok) { location.replace("/"); return; }
    erro.textContent = (await r.json()).erro;
    $("#codigo").select();
  } catch { erro.textContent = "O computador não respondeu. Veja se o painel está aberto nele"; }
  erro.hidden = false; botao.disabled = false;
});
