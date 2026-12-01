/* Lineage des tables : graphe SVG dessiné dans la page, sans bibliothèque ni appel à Internet.
   Repris du prototype (fonctions interactive et draggable de template.html) : blocs déplaçables par leur en-tête,
   zoom à la molette, déplacement du fond, « Réorganiser ». Les données viennent de la page (json_script). */
(function () {
  "use strict";
  const source = document.getElementById("donnees-lineage");
  const host = document.getElementById("graphe");
  const panneau = document.getElementById("panneau");
  if (!source || !host) return;
  const D = JSON.parse(source.textContent);
  const NS = "http://www.w3.org/2000/svg";
  const BW = 280, HH = 44, RH = 19, PIED = 22, NOTE = 16, GX = 150, GY = 28;

  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  function el(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  function txt(parent, x, y, s, cls, anchor) {
    const t = el("text", {x, y, class: cls, "text-anchor": anchor || "start"}, parent);
    t.textContent = s;
    return t;
  }
  const court = (s, n) => (s.length > n ? s.slice(0, n - 1) + "…" : s);
  const titre = b => `${b.schema}.${b.nom}`;

  const blocs = {};
  D.blocs.forEach(b => { b.ouvert = false; blocs[b.cle] = b; });
  const voisins = {};
  D.blocs.forEach(b => (voisins[b.cle] = []));
  D.liens.forEach(l => { voisins[l.de].push(l.vers); voisins[l.vers].push(l.de); });

  const visibles = b => (b.ouvert ? b.colonnes.length : Math.min(b.colonnes.length, D.colonnes_visibles));
  const notes = b => (b.boucles.length ? 1 : 0) + (b.sans_source.length ? 1 : 0);
  const hauteur = b => HH + Math.max(visibles(b), 1) * RH + (b.colonnes.length > D.colonnes_visibles ? PIED : 0) + notes(b) * NOTE + 8;

  /* ---- mise en page en couches : une colonne par distance à la table de départ (amont à gauche, aval à droite) */
  let pos = {};
  function placer() {
    // On essaie plusieurs hauteurs de colonne et on garde celle qui donne le plus grand zoom pour ce cadre.
    const W = host.clientWidth || 900, Hc = host.clientHeight || 600;
    let meilleur = null;
    for (let hm = 700; hm <= 6000; hm += 150) {
      empiler(hm);
      const b = bornes(), k = Math.min((W - 40) / b.w, (Hc - 60) / b.h);
      if (!meilleur || k > meilleur.k + 1e-9) meilleur = {k, hm};
    }
    empiler(meilleur.hm);
  }
  function empiler(HAUTEUR_MAX) {
    const parCouche = {};
    D.blocs.forEach(b => (parCouche[b.couche] = parCouche[b.couche] || []).push(b));
    const couches = Object.keys(parCouche).map(Number).sort((a, b) => a - b);
    const ordre = {};
    // Du centre vers les bords : chaque table se place près de la moyenne de ses voisines déjà placées.
    [...couches].sort((a, b) => Math.abs(a) - Math.abs(b)).forEach(c => {
      const L = parCouche[c];
      L.forEach(b => {
        const v = voisins[b.cle].filter(x => ordre[x] != null && Math.abs(blocs[x].couche) < Math.abs(c));
        b._bc = v.length ? v.reduce((s, x) => s + ordre[x] / parCouche[blocs[x].couche].length, 0) / v.length : 2;
      });
      L.sort((a, b) => a._bc - b._bc || a.nom.localeCompare(b.nom));
      L.forEach((b, i) => (ordre[b.cle] = i));
    });
    // Un niveau trop haut est réparti sur plusieurs colonnes côte à côte (graphe plus large que haut).
    const colonnes = [];
    couches.forEach(c => {
      const L = parCouche[c], total = L.reduce((s, b) => s + hauteur(b) + GY, -GY);
      const n = Math.max(1, Math.ceil(total / HAUTEUR_MAX)), cible = total / n;
      let col = [], h = 0;
      L.forEach(b => {
        if (col.length && h + hauteur(b) > cible + GY) { colonnes.push({c, L: col, h: h - GY}); col = []; h = 0; }
        col.push(b); h += hauteur(b) + GY;
      });
      colonnes.push({c, L: col, h: h - GY, fin: true});
    });
    const H = Math.max(...colonnes.map(k => k.h));
    pos = {};
    let x = 0;
    colonnes.forEach(k => {
      let y = (H - k.h) / 2;
      k.L.forEach(b => { pos[b.cle] = {x, y}; y += hauteur(b) + GY; });
      x += BW + (k.fin ? GX : GX / 3);
    });
  }
  function bornes() {
    const v = D.blocs.map(b => [pos[b.cle], hauteur(b)]);
    const x0 = Math.min(...v.map(([p]) => p.x)), y0 = Math.min(...v.map(([p]) => p.y));
    return {x0, y0, w: Math.max(...v.map(([p]) => p.x)) + BW - x0, h: Math.max(...v.map(([p, h]) => p.y + h)) - y0};
  }

  /* ---- zoom (molette), déplacement du fond, boutons */
  const svg = el("svg", {role: "img", "aria-label": host.getAttribute("aria-label") || "Lineage"}, host);
  const vue = el("g", {}, svg), gLiens = el("g", {}, vue), gEtiq = el("g", {}, vue), gBlocs = el("g", {}, vue);
  const st = {k: 1, tx: 0, ty: 0};
  const appliquer = () => vue.setAttribute("transform", `translate(${st.tx},${st.ty}) scale(${st.k})`);
  svg.addEventListener("wheel", e => {
    e.preventDefault();
    const r = svg.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
    const k2 = Math.min(2.5, Math.max(0.15, st.k * (e.deltaY < 0 ? 1.12 : 1 / 1.12)));
    st.tx = mx - (mx - st.tx) * k2 / st.k; st.ty = my - (my - st.ty) * k2 / st.k; st.k = k2; appliquer();
  }, {passive: false});
  let pan = null;
  svg.addEventListener("pointerdown", e => {
    if (e.target.closest("[data-glisse]")) return;
    pan = {x: e.clientX, y: e.clientY, tx: st.tx, ty: st.ty, bouge: false};
    svg.setPointerCapture(e.pointerId); svg.style.cursor = "grabbing";
  });
  svg.addEventListener("pointermove", e => {
    if (!pan) return;
    if (Math.hypot(e.clientX - pan.x, e.clientY - pan.y) > 3) pan.bouge = true;
    st.tx = pan.tx + e.clientX - pan.x; st.ty = pan.ty + e.clientY - pan.y; appliquer();
  });
  const finPan = () => { pan = null; svg.style.cursor = "grab"; };
  svg.addEventListener("pointerup", e => { if (pan && !pan.bouge && e.target === svg) choisir(null); finPan(); });
  svg.addEventListener("pointercancel", finPan);
  function ajuster() {
    const b = bornes(), W = host.clientWidth, H = host.clientHeight;
    st.k = Math.min(1.1, Math.max(0.15, Math.min((W - 40) / b.w, (H - 60) / b.h)));
    st.tx = (W - b.w * st.k) / 2 - b.x0 * st.k; st.ty = Math.max(46, (H - b.h * st.k) / 2) - b.y0 * st.k; appliquer();
  }
  function zoomer(f) {
    const W = host.clientWidth / 2, H = host.clientHeight / 2, k2 = Math.min(2.5, Math.max(0.15, st.k * f));
    st.tx = W - (W - st.tx) * k2 / st.k; st.ty = H - (H - st.ty) * k2 / st.k; st.k = k2; appliquer();
  }
  const outils = document.createElement("div");
  outils.className = "outils-graphe";
  outils.innerHTML = '<button type="button" class="secondaire" data-a="plus" aria-label="Zoomer">+</button>' +
    '<button type="button" class="secondaire" data-a="moins" aria-label="Dézoomer">−</button>' +
    '<button type="button" class="secondaire" data-a="ajuster">Ajuster</button>' +
    '<button type="button" class="secondaire" data-a="reorganiser">Réorganiser</button>';
  outils.addEventListener("click", e => {
    const a = e.target.closest("button") && e.target.closest("button").dataset.a;
    if (a === "plus") zoomer(1.2);
    if (a === "moins") zoomer(1 / 1.2);
    if (a === "ajuster") ajuster();
    if (a === "reorganiser") { placer(); dessinerBlocs(); dessinerLiens(); ajuster(); }
  });
  host.appendChild(outils);

  /* Rend un élément déplaçable ; surMouvement(dx, dy) en coordonnées du graphe ; surClic si pas de déplacement. */
  function glissable(g, surMouvement, surClic) {
    g.setAttribute("data-glisse", "1");
    let d = null;
    g.addEventListener("pointerdown", e => {
      if (e.button !== 0) return;
      e.stopPropagation(); d = {x: e.clientX, y: e.clientY, bouge: false}; g.setPointerCapture(e.pointerId);
    });
    g.addEventListener("pointermove", e => {
      if (!d) return;
      if (!d.bouge && Math.hypot(e.clientX - d.x, e.clientY - d.y) < 4) return;
      d.bouge = true; surMouvement((e.clientX - d.x) / st.k, (e.clientY - d.y) / st.k); d.x = e.clientX; d.y = e.clientY;
    });
    g.addEventListener("pointerup", e => { if (d && !d.bouge && surClic) surClic(e); d = null; });
  }

  /* ---- les liens, avec le nom du job au milieu */
  let choix = null;  // {type: "bloc"|"lien", cle | lien}
  const traits = [];
  const SCHEMAS = D.vision === "schemas";
  function etiquette(l) {
    if (l.libelle) return l.libelle;
    if (l.nature === "vue") return "vue";
    if (!l.jobs.length) return "";
    return court(l.jobs[0].nom, 34) + (l.jobs.length > 1 ? ` +${l.jobs.length - 1}` : "");
  }
  function dessinerLiens() {
    gLiens.innerHTML = ""; gEtiq.innerHTML = ""; traits.length = 0;
    D.liens.forEach(l => {
      const a = pos[l.de], b = pos[l.vers];
      if (!a || !b) return;
      let x1 = a.x + BW, x2 = b.x;
      const y1 = a.y + HH / 2, y2 = b.y + HH / 2;
      if (x2 < x1 - 10) { x1 = a.x; x2 = b.x + BW; }        // bloc déplacé à gauche : on sort par l'autre côté
      const dx = Math.max(50, Math.abs(x2 - x1) / 2) * (x2 >= x1 ? 1 : -1);
      const jamais = l.jobs.length && l.jobs.every(j => j.statut === "jamais");
      const vue = l.nature === "vue";
      const cls = "lien" + (vue ? " vue" : "") + (jamais ? " jamais" : "");
      const p = el("path", {d: `M${x1},${y1} C${x1 + dx},${y1} ${x2 - dx},${y2} ${x2},${y2}`, class: cls}, gLiens);
      const texte = etiquette(l);
      let g = null;
      if (texte) {
        g = el("g", {class: "etiquette" + (vue ? " vue" : ""), tabindex: 0, role: "button",
                     "aria-label": "Lien " + texte}, gEtiq);
        const r = el("rect", {rx: 6, height: 18}, g);
        const t = txt(g, 0, 0, texte, "", "middle");
        const w = t.getComputedTextLength() + 14;
        const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
        r.setAttribute("x", mx - w / 2); r.setAttribute("y", my - 9); r.setAttribute("width", w);
        t.setAttribute("x", mx); t.setAttribute("y", my + 4);
        g.addEventListener("click", () => choisir({type: "lien", lien: l}));
        g.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); choisir({type: "lien", lien: l}); } });
      }
      traits.push({p, g, l});
    });
    peindre();
  }

  /* ---- les blocs : en-tête (schéma, nom), colonnes, « + N colonnes », notes */
  const groupes = {};
  function dessinerBloc(b) {
    let g = groupes[b.cle];
    if (g) g.innerHTML = ""; else { g = el("g", {}, gBlocs); groupes[b.cle] = g; }
    g.setAttribute("class", "bloc" + (b.cle === D.depart ? " depart" : ""));
    g.setAttribute("transform", `translate(${pos[b.cle].x},${pos[b.cle].y})`);
    const h = hauteur(b);
    el("rect", {width: BW, height: h, rx: 10, class: "bloc-boite"}, g);
    const tete = el("g", {class: "bloc-entete", tabindex: 0, role: "button", "aria-label": `${b.type} ${titre(b)}`}, g);
    el("path", {d: `M0,10 a10,10 0 0 1 10,-10 h${BW - 20} a10,10 0 0 1 10,10 v${HH - 10} h-${BW} z`, class: "bloc-entete-fond"}, tete);
    txt(tete, 12, 17, court(b.schema + (b.type === "vue" ? " · VUE" : ""), 40).toUpperCase(), "bloc-schema");
    txt(tete, 12, 34, court(b.nom, 32), "bloc-nom");
    el("title", {}, tete).textContent = `${titre(b)} : cliquer pour le détail, glisser pour déplacer`;
    glissable(tete, (dx, dy) => {
      pos[b.cle].x += dx; pos[b.cle].y += dy;
      g.setAttribute("transform", `translate(${pos[b.cle].x},${pos[b.cle].y})`); dessinerLiens();
    }, () => choisir({type: "bloc", cle: b.cle}));
    tete.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); choisir({type: "bloc", cle: b.cle}); } });
    el("line", {x1: 0, x2: BW, y1: HH, y2: HH, stroke: "var(--bord)"}, g);
    let y = HH;
    if (!b.colonnes.length) { txt(g, 12, y + 14, "colonnes inconnues", "bloc-note"); y += RH; }
    b.colonnes.slice(0, visibles(b)).forEach(c => {
      if (c.pk) txt(g, 12, y + 13, "PK", "bloc-pk");
      txt(g, SCHEMAS ? 12 : 32, y + 13, court(c.n, SCHEMAS ? 30 : 21), "bloc-col");
      txt(g, BW - 10, y + 13, court(c.t, 13), "bloc-type", "end");
      y += RH;
    });
    if (b.colonnes.length > D.colonnes_visibles) {
      const reste = b.colonnes.length - D.colonnes_visibles;
      const plus = txt(g, 12, y + 15, b.ouvert ? "− Réduire" : `+ ${reste} colonne${reste > 1 ? "s" : ""}`, "bloc-plus");
      plus.setAttribute("role", "button"); plus.setAttribute("tabindex", "0"); plus.setAttribute("data-glisse", "1");
      const basculer = () => { b.ouvert = !b.ouvert; restaquer(b); };
      plus.addEventListener("pointerdown", e => e.stopPropagation());
      plus.addEventListener("click", basculer);
      plus.addEventListener("keydown", e => { if (e.key === "Enter") basculer(); });
      y += PIED;
    }
    if (b.boucles.length) { txt(g, 12, y + 13, "↻ mise à jour sur place par " + court(b.boucles.map(j => j.nom).join(", "), 26), "bloc-note"); y += NOTE; }
    if (b.sans_source.length) { txt(g, 12, y + 13, "◂ écrite sans table source par " + court(b.sans_source.map(j => j.nom).join(", "), 22), "bloc-note"); }
  }
  function dessinerBlocs() { D.blocs.forEach(dessinerBloc); peindre(); }
  /* Après « + N colonnes » : on décale les blocs placés sous celui-ci, dans la même colonne. */
  function restaquer(bloc) {
    const x = pos[bloc.cle].x;
    const L = D.blocs.filter(b => Math.abs(pos[b.cle].x - x) < BW / 2 && pos[b.cle].y >= pos[bloc.cle].y)
      .sort((a, b) => pos[a.cle].y - pos[b.cle].y);
    let y = pos[bloc.cle].y;
    L.forEach(b => { pos[b.cle].y = Math.max(pos[b.cle].y, y); y = pos[b.cle].y + hauteur(b) + GY; dessinerBloc(b); });
    dessinerLiens();
  }

  /* ---- sélection : le chemin de la table s'allume, le panneau montre le détail */
  function peindre() {
    D.blocs.forEach(b => groupes[b.cle] && groupes[b.cle].classList.toggle("choisi", !!choix && choix.type === "bloc" && choix.cle === b.cle && b.cle !== D.depart));
    traits.forEach(({p, g, l}) => {
      const on = !!choix && (choix.type === "lien" ? choix.lien === l : (l.de === choix.cle || l.vers === choix.cle));
      p.classList.toggle("allume", on);
      if (g) g.classList.toggle("choisi", on);
    });
  }
  const lienJob = j => `<li><a class="mono" href="${esc(j.url)}">${esc(j.nom)}</a><span class="aide">${esc(j.quand)}</span></li>`;
  const lienTable = cle => `<a class="mono" href="#" data-choisir="${esc(cle)}">${esc(titre(blocs[cle]))}</a>`;
  const uniq = a => [...new Set(a)];
  /* Vue d'ensemble : une flèche liste ses paires de tables (chacune mène à son lineage). */
  const lignePaire = x => `<li><a class="mono" href="${esc(x.url)}">${esc(x.de)} → ${esc(x.vers)}</a>` +
    `<span class="aide">${x.vue ? "lue par la vue" : esc(court(x.jobs.join(", "), 90))}</span></li>`;
  function choisirSchemas(c) {
    if (c.type === "lien") {
      const l = c.lien;
      panneau.innerHTML = `<h2>${esc(l.de.slice(7))} → ${esc(l.vers.slice(7))}</h2>
        <p class="aide">${l.nb_paires} lien${l.nb_paires > 1 ? "s" : ""} entre tables, ${l.nb_jobs} job${l.nb_jobs > 1 ? "s" : ""}${l.nb_vues ? `, ${l.nb_vues} par une vue` : ""}. Cliquez sur une paire pour ouvrir le lineage de la table écrite.</p>
        <ul>${l.paires.map(lignePaire).join("")}</ul>` +
        (l.paires.length < l.nb_paires ? `<p class="aide">${l.paires.length} premiers sur ${l.nb_paires}.</p>` : "");
      return;
    }
    const b = blocs[c.cle];
    const vers = D.liens.filter(l => l.de === b.cle), depuis = D.liens.filter(l => l.vers === b.cle);
    const flux = (L, cote) => `<ul>${L.map(l => `<li><a href="#" data-lien="${esc(l.de)}|${esc(l.vers)}">${esc(l[cote].slice(7))}</a><span class="aide">${esc(l.libelle)}</span></li>`).join("")}</ul>`;
    panneau.innerHTML = `<h2 class="mono">${esc(b.nom)}</h2>
      <p><a href="${esc(b.url)}">Les tables du schéma dans Données</a></p>` +
      (depuis.length ? `<h3>Alimenté par</h3>${flux(depuis, "de")}` : "") +
      (vers.length ? `<h3>Alimente</h3>${flux(vers, "vers")}` : "") +
      (b.internes.length ? `<h3>Flux internes (${b.internes.length}, ${b.nb_jobs_internes} jobs)</h3><ul>${b.internes.map(lignePaire).join("")}</ul>` : "") +
      (b.entrees.length ? `<h3>Alimentées sans table source</h3><p class="aide">Points d'entrée : écrites par un job qui lit un fichier, une API ou une table absente de l'export.</p>
        <ul>${b.entrees.map(x => `<li><a class="mono" href="${esc(x.url)}">${esc(x.n)}</a></li>`).join("")}</ul>` : "");
  }
  function choisir(c) {
    choix = c; peindre();
    if (!panneau) return;
    if (!c) { panneau.innerHTML = "<h2>Détail</h2><p class='aide'>Cliquez sur un bloc ou sur l'étiquette d'un lien.</p>"; return; }
    if (SCHEMAS) return choisirSchemas(c);
    if (c.type === "lien") {
      const l = c.lien;
      panneau.innerHTML = `<h2>${l.nature === "vue" ? "Lu par une vue" : l.jobs.length + " job" + (l.jobs.length > 1 ? "s" : "")}</h2>
        <p>${lienTable(l.de)} <span class="aide">→</span> ${lienTable(l.vers)}</p>` +
        (l.nature === "vue" ? `<p class="aide">La vue lit cette table (dépendances déclarées dans la base).</p>` : "") +
        (l.jobs.length ? `<h3>Jobs qui font passer la donnée</h3><ul>${l.jobs.map(lienJob).join("")}</ul>` +
          (l.jobs.some(j => j.confiance === "certain") ? `<p class="aide"><b>Certain</b> : lu dans le flux du job, le composant qui lit la première table alimente celui qui écrit la seconde (lookup compris).</p>` : "") +
          (l.jobs.some(j => j.confiance !== "certain") ? `<p class="aide"><b>Déduit</b> : le job lit l'une et écrit l'autre, sans suivi de son flux (lecture Git ancienne).</p>` : "") : "");
    } else {
      const b = blocs[c.cle];
      const amont = D.liens.filter(l => l.vers === b.cle).map(l => l.de), aval = D.liens.filter(l => l.de === b.cle).map(l => l.vers);
      panneau.innerHTML = `<h2 class="mono">${esc(b.schema)}.${esc(b.nom)}</h2>
        <p class="aide">${b.type} · ${b.colonnes.length} colonne${b.colonnes.length > 1 ? "s" : ""}${b.lignes != null ? " · " + Number(b.lignes).toLocaleString("fr-FR") + " lignes (estimation)" : ""}</p>
        <p><a href="${esc(b.url)}">Fiche de la ${b.type}</a>${b.cle !== D.depart ? ` · <a href="${esc(window.URL_RECENTRER + encodeURIComponent(b.cle))}">Centrer le lineage ici</a>` : ""}</p>` +
        (amont.length ? `<h3>Vient de</h3><ul>${uniq(amont).map(x => "<li>" + lienTable(x) + "</li>").join("")}</ul>` : "") +
        (aval.length ? `<h3>Va vers</h3><ul>${uniq(aval).map(x => "<li>" + lienTable(x) + "</li>").join("")}</ul>` : "") +
        (b.boucles.length ? `<h3>Mise à jour sur place par</h3><ul>${b.boucles.map(lienJob).join("")}</ul>` : "") +
        (b.sans_source.length ? `<h3>Écrite sans table source connue par</h3><ul>${b.sans_source.map(lienJob).join("")}</ul>
          <p class="aide">Ces jobs lisent un fichier, une API ou une table absente de l'export de la base.</p>` : "");
    }
  }
  if (panneau) panneau.addEventListener("click", e => {
    const a = e.target.closest("[data-choisir]");
    if (a) { e.preventDefault(); choisir({type: "bloc", cle: a.dataset.choisir}); }
    const f = e.target.closest("[data-lien]");
    if (f) {
      e.preventDefault();
      const [de, vers] = f.dataset.lien.split("|");
      const l = D.liens.find(x => x.de === de && x.vers === vers);
      if (l) choisir({type: "lien", lien: l});
    }
  });

  placer();
  dessinerBlocs();
  dessinerLiens();
  requestAnimationFrame(ajuster);
  if (D.depart) choisir({type: "bloc", cle: D.depart});
})();
