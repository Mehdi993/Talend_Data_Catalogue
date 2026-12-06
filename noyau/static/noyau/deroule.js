// Déroulé d'un job : choisir une étape (frise), choisir un bloc du graphe (détail), surligner son chemin.
// Le graphe est calculé côté serveur (jobs/deroule.py) ; ce script ne fait que montrer, masquer et surligner.
(function () {
  const racine = document.getElementById("deroule");
  if (!racine) return;
  const details = JSON.parse(document.getElementById("deroule-details").textContent || "{}");
  const images = JSON.parse((document.getElementById("deroule-images") || {}).textContent || "{}");
  const mappings = JSON.parse((document.getElementById("deroule-mappings") || {}).textContent || "{}");
  const zoneMapping = document.getElementById("mapping-complet");
  const panneauDetail = racine.querySelector(".graphe-detail");
  const boutonEnsemble = racine.querySelector("[data-graphe-choix]");
  const videDetail = panneauDetail.innerHTML;
  let courant = null;

  function choisirGraphe(id) {
    if (!racine.querySelector(`[data-panneau="${CSS.escape(id)}"]`)) return;
    courant = id;
    racine.querySelectorAll("[data-panneau]").forEach(p => { p.hidden = p.dataset.panneau !== id; });
    racine.querySelectorAll(".dr-etape[data-graphe]").forEach(e => e.classList.toggle("choisie", e.dataset.graphe === id));
    if (boutonEnsemble) boutonEnsemble.classList.toggle("choisie", id === "ensemble");
    panneauDetail.innerHTML = videDetail;
    fermerMapping();
  }

  function voisins(svg, id) {
    // Tout ce qui est en amont et en aval du bloc, en suivant les liens.
    const liens = [...svg.querySelectorAll(".g-lien")];
    const garder = new Set([id]);
    for (const sens of [["de", "a"], ["a", "de"]]) {
      const pile = [id];
      while (pile.length) {
        const n = pile.pop();
        for (const l of liens) {
          if (l.dataset[sens[0]] === n && !garder.has(l.dataset[sens[1]])) {
            garder.add(l.dataset[sens[1]]); pile.push(l.dataset[sens[1]]);
          }
        }
      }
    }
    return garder;
  }

  function surligner(svg, id) {
    if (!id) {
      svg.classList.remove("filtre");
      svg.querySelectorAll(".actif").forEach(e => e.classList.remove("actif"));
      return;
    }
    const garder = voisins(svg, id);
    svg.classList.add("filtre");
    svg.querySelectorAll(".g-noeud").forEach(n => n.classList.toggle("actif", garder.has(n.dataset.id)));
    svg.querySelectorAll(".g-lien").forEach(l => l.classList.toggle("actif", garder.has(l.dataset.de) && garder.has(l.dataset.a)));
  }

  // Texte de code dans un élément : les variables de contexte sont surlignées (nœuds texte, jamais de HTML).
  function ecrireCode(el, texte) {
    texte.split(/(context\.\w+)/).forEach((morceau, i) => {
      if (i % 2) { const m = document.createElement("mark"); m.className = "ctx"; m.textContent = morceau; el.append(m); }
      else if (morceau) el.append(morceau);
    });
  }

  function el(tag, classe, texte) {
    const e = document.createElement(tag);
    if (classe) e.className = classe;
    if (texte !== undefined) e.textContent = texte;
    return e;
  }

  function fermerMapping() {
    if (zoneMapping) { zoneMapping.hidden = true; zoneMapping.replaceChildren(); }
  }

  // Mapping complet d'un tMap, sur toute la largeur : une ligne par colonne (cible, type, origine, règle), les calculs
  // répétés écrits une fois et numérotés ; recherche, filtre par règle et export CSV (séparateur « ; »).
  const REGLES = [["calculée", "Calculées"], ["renommée", "Renommées"], ["recopiée", "Recopiées"],
                  ["constante", "Constantes"], ["vide", "Vides"]];

  function ouvrirMapping(nom, sorties) {
    zoneMapping.replaceChildren();
    const tete = el("div", "mapping-tete");
    tete.append(el("h3", "", `Mapping complet · ${nom}`));
    const fermer = el("button", "bouton-lien", "Fermer ✕"); fermer.type = "button";
    fermer.addEventListener("click", fermerMapping);
    tete.append(fermer);
    zoneMapping.append(tete);

    const outils = el("div", "mapping-outils");
    const champ = el("input", "calc-recherche"); champ.type = "search"; champ.placeholder = "Chercher une colonne, une origine, une formule…";
    outils.append(champ);
    const toutes = sorties.flatMap(so => so.colonnes);
    const filtres = el("div", "filtres");
    let regle = "";
    const puces = [["", `Toutes (${toutes.length})`], ...REGLES.map(([r, l]) => [r, `${l} (${toutes.filter(c => c.regle === r).length})`])]
      .filter(([r, l]) => !r || toutes.some(c => c.regle === r))
      .map(([r, l]) => { const b = el("button", "puce", l); b.type = "button"; b.dataset.regle = r; b.setAttribute("aria-pressed", r ? "false" : "true"); filtres.append(b); return b; });
    outils.append(filtres);
    const csv = el("button", "secondaire", "Exporter en CSV"); csv.type = "button";
    outils.append(csv);
    zoneMapping.append(outils);

    const lignes = [];
    for (const so of sorties) {
      const bloc = el("section", "mapping-sortie");
      const h = el("h4", "", `Sortie ${so.nom}`); h.append(el("span", "aide", ` · ${so.bilan}`)); bloc.append(h);
      if (so.filtre) { const f = el("p", "mapping-filtre", "Filtre de sortie : "); const c = el("code"); ecrireCode(c, so.filtre); f.append(c); bloc.append(f); }
      if (so.calculs.length) {
        const ul = el("ul", "mapping-calculs");
        for (const k of so.calculs) {
          const li = el("li"); li.append(el("strong", "", `Calcul n°${k.numero}`), el("span", "aide", ` · ${k.colonnes} colonnes · X = la colonne d'origine`));
          const c = el("div", "calc-code"); ecrireCode(c, k.calcul); li.append(c); ul.append(li);
        }
        bloc.append(ul);
      }
      const table = el("table", "mapping-table");
      const thead = el("thead"); const trh = el("tr");
      for (const t of ["Colonne cible", "Type", "Origine", "Règle"]) trh.append(el("th", "", t));
      thead.append(trh); table.append(thead);
      const tbody = el("tbody");
      for (const c of so.colonnes) {
        const tr = el("tr");
        tr.append(el("td", "mono", c.cible));
        tr.append(el("td", "mono aide", c.type + (c.nullable ? "" : " · non nul")));
        tr.append(el("td", "mono", c.origine || "—"));
        const td = el("td", `regle regle-${c.regle}`);
        if (c.regle === "calculée" && c.calcul) td.append(el("span", "mp-regle", `calcul n°${c.calcul}`));
        else if (c.regle === "calculée" || c.regle === "constante") { const code = el("div", "calc-code"); ecrireCode(code, c.expression); td.append(code); }
        else td.append(el("span", "mp-regle", c.regle === "vide" ? "vide (null)" : c.regle));
        tr.append(td);
        tr.dataset.regle = c.regle;
        tr.dataset.texte = [c.cible, c.origine, c.expression].join(" ").toLowerCase();
        tbody.append(tr); lignes.push(tr);
      }
      table.append(tbody); bloc.append(table); zoneMapping.append(bloc);
    }

    const filtrer = () => {
      const q = champ.value.trim().toLowerCase();
      lignes.forEach(tr => { tr.hidden = (regle && tr.dataset.regle !== regle) || (q && !tr.dataset.texte.includes(q)); });
    };
    champ.addEventListener("input", filtrer);
    filtres.addEventListener("click", ev => {
      const b = ev.target.closest("[data-regle]"); if (!b) return;
      regle = b.dataset.regle; puces.forEach(p => p.setAttribute("aria-pressed", p === b ? "true" : "false")); filtrer();
    });
    csv.addEventListener("click", () => {
      const champCsv = v => `"${String(v ?? "").replace(/"/g, '""')}"`;
      const out = [["Sortie", "Colonne cible", "Type", "Non nul", "Origine", "Règle", "Calcul n°", "Expression"].map(champCsv).join(";")];
      for (const so of sorties) for (const c of so.colonnes)
        out.push([so.nom, c.cible, c.type, c.nullable ? "" : "oui", c.origine, c.regle, c.calcul || "", c.expression].map(champCsv).join(";"));
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob(["﻿" + out.join("\r\n")], { type: "text/csv;charset=utf-8" }));
      a.download = `${racine.dataset.job || "job"}_${nom.replace(/\W+/g, "_")}_mapping.csv`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    });
    zoneMapping.hidden = false;
    zoneMapping.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function montrerDetail(svg, noeud) {
    fermerMapping();
    svg.querySelectorAll(".g-noeud.choisi").forEach(n => n.classList.remove("choisi"));
    noeud.classList.add("choisi");
    const lignes = (details[courant] || {})[noeud.dataset.id] || [];
    const titre = noeud.querySelector("title").textContent.split("\n")[0];
    const dl = document.createElement("dl");
    for (const [libelle, valeur] of lignes) {
      if (!valeur) continue;
      const dt = document.createElement("dt"); dt.textContent = libelle;
      const dd = document.createElement("dd");
      // Code et requêtes tels qu'écrits dans le job ; les variables de contexte sont surlignées (texte seulement).
      const code = /^(Requête|Code|Imports|Condition|Variables)|renommées$|constantes$/.test(libelle) || /\n|context\.\w|globalMap/.test(valeur) || valeur.length > 90;
      if (code) {
        dd.className = "code";
        ecrireCode(dd, valeur);
      } else dd.textContent = valeur;
      dl.append(dt, dd);
    }
    panneauDetail.replaceChildren();
    const h = document.createElement("h3"); h.textContent = titre;
    panneauDetail.append(h, dl);
    const mapping = (mappings[courant] || {})[noeud.dataset.id];
    if (mapping && zoneMapping) {
      const nb = mapping.reduce((t, so) => t + so.colonnes.length, 0);
      const b = el("button", "secondaire", `Ouvrir le mapping complet (${nb} colonnes) ↓`); b.type = "button";
      b.addEventListener("click", () => ouvrirMapping(`${titre} (${noeud.dataset.id})`, mapping));
      panneauDetail.append(b);
    }
    // tMap : la fenêtre de mapping telle qu'enregistrée par le Studio (image du .screenshot).
    if (images[noeud.dataset.id]) {
      const a = el("a", "lien-studio", "Voir la fenêtre de mapping dans le Studio ↗");
      a.href = images[noeud.dataset.id]; a.target = "_blank"; a.rel = "noopener";
      panneauDetail.append(a);
    }
    // Depuis la vue d'ensemble, une étape ouvre son propre graphe.
    if (courant === "ensemble" && noeud.dataset.id.startsWith("etape-")) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "bouton-lien"; b.textContent = "Voir le flux de cette étape →";
      b.addEventListener("click", () => choisirGraphe(noeud.dataset.id.slice(6)));
      panneauDetail.append(b);
    }
  }

  racine.addEventListener("click", ev => {
    const etape = ev.target.closest(".dr-etape[data-graphe]");
    if (etape) return choisirGraphe(etape.dataset.graphe);
    if (ev.target.closest("[data-graphe-choix]")) return choisirGraphe("ensemble");
    const noeud = ev.target.closest(".g-noeud");
    if (noeud) { const svg = noeud.closest("svg"); surligner(svg, noeud.dataset.id); return montrerDetail(svg, noeud); }
    const svg = ev.target.closest("svg.graphe-job");
    if (svg) { surligner(svg, null); svg.querySelectorAll(".choisi").forEach(n => n.classList.remove("choisi")); panneauDetail.innerHTML = videDetail; fermerMapping(); }
  });
  racine.addEventListener("keydown", ev => {
    if (ev.key !== "Enter" && ev.key !== " ") return;
    const cible = ev.target.closest(".g-noeud, .dr-etape[data-graphe]");
    if (cible) { ev.preventDefault(); cible.dispatchEvent(new MouseEvent("click", { bubbles: true })); }
  });
  racine.addEventListener("mouseover", ev => {
    const noeud = ev.target.closest(".g-noeud");
    const svg = ev.target.closest("svg.graphe-job");
    if (noeud && svg && !svg.querySelector(".choisi")) surligner(svg, noeud.dataset.id);
  });
  racine.addEventListener("mouseout", ev => {
    const svg = ev.target.closest("svg.graphe-job");
    if (svg && !svg.querySelector(".choisi") && !svg.contains(ev.relatedTarget)) surligner(svg, null);
  });
  const tech = document.getElementById("voir-tech");
  if (tech) {
    const appliquer = () => racine.classList.toggle("voir-tech", tech.checked);
    tech.addEventListener("change", () => { appliquer(); try { localStorage.setItem("deroule-tech", tech.checked ? "1" : ""); } catch (e) {} });
    try { tech.checked = localStorage.getItem("deroule-tech") === "1"; } catch (e) {}
    appliquer();
  }
  choisirGraphe(racine.dataset.defaut);

  // Matrice : une ligne ouvre le flux de l'étape ; export CSV (séparateur « ; » pour Excel en français).
  const matrice = document.querySelector("table.matrice");
  if (!matrice) return;
  const sectionTables = document.getElementById("tables");
  sectionTables.addEventListener("click", ev => {
    const b = ev.target.closest("[data-vue-tables]");
    if (!b) return;
    const vue = b.dataset.vueTables;
    sectionTables.querySelectorAll("[data-vue-tables]").forEach(x => x.classList.toggle("choisie", x === b));
    sectionTables.querySelectorAll("[data-vue]").forEach(x => { x.hidden = x.dataset.vue !== vue; });
  });
  matrice.addEventListener("click", ev => {
    const tr = ev.target.closest("tbody tr[data-graphe]");
    if (!tr) return;
    choisirGraphe(tr.dataset.graphe);
    racine.scrollIntoView({ behavior: "smooth", block: "start" });
  });
  document.getElementById("matrice-csv").addEventListener("click", () => {
    const champ = v => `"${String(v).replace(/"/g, '""')}"`;
    const noms = [...matrice.querySelectorAll(".matrice-colonnes th")].map(th => th.title.split(" · ")[0]);
    const lignes = [["Étape", "Titre", ...noms].map(champ).join(";")];
    const libelles = { L: "lecture", E: "écriture", LE: "lecture et écriture" };
    matrice.querySelectorAll("tbody tr").forEach(tr => {
      const num = tr.querySelector(".num-etape").textContent;
      const titre = tr.querySelector(".matrice-etape").title;
      const cases = [...tr.querySelectorAll("td")].slice(2).map(td => libelles[td.dataset.code] || "");
      lignes.push([num, titre, ...cases].map(champ).join(";"));
    });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob(["﻿" + lignes.join("\r\n")], { type: "text/csv;charset=utf-8" }));
    a.download = `${matrice.dataset.job}_matrice.csv`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });
})();
