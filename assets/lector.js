"use strict";
const one = s => document.querySelector(s);
const all = s => [...document.querySelectorAll(s)];
const normalize = s => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
if (one("#buscar")) {
  const cards = all(".entrada"), fields = all(".filtros input, .filtros select");
  const filter = () => {
    const [term, area, turn, day] = fields.map(f => f.value);
    let n = 0;
    for (const card of cards) {
      const keep = normalize(card.textContent).includes(normalize(term.trim())) &&
        (!area || card.dataset.areas.split(" ").includes(area)) &&
        (!turn || turn === card.dataset.turn) && (!day || day === card.dataset.day);
      card.hidden = !keep;
      if (keep) n++;
    }
    one("#cuenta").textContent = n === 1 ? "1 edición" : n + " ediciones";
  };
  fields.forEach(f => f.addEventListener("input", filter));
  one("#limpiar").onclick = () => { fields.forEach(f => f.value = ""); filter(); };
  filter();
}
if (one("#radio")) {
  const slider = one("#radio");
  const draw = () => {
    const r = Number(slider.value);
    all("[data-lado]").forEach(e => e.style.display = r >= Number(e.dataset.lado) ? "" : "none");
    one("#estado").textContent = r < 100 ? "Cuatro componentes" :
      r < Math.sqrt(20000) ? "Un ciclo sin rellenar" : "Complejo contráctil";
    one("#valor").textContent = "r = " + (r / 100).toFixed(2);
  };
  slider.oninput = draw;
  draw();
}
if (one(".formula")) {
  window.MathJax = {
    tex: { packages: ["base", "ams", "noundefined"], maxBuffer: 2048 },
    options: {enableMenu:false, enableAssistiveMml:false, ignoreHtmlClass:"ignorar", processHtmlClass:"formula"},
    svg: {fontCache:"local"}
  };
  const script = document.createElement("script");
  script.src = "tex-svg.js";
  document.head.append(script);
}
