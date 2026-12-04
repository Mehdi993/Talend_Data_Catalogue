// Déroulé d'un job : choisir une étape (frise), choisir un bloc du graphe (détail), surligner son chemin.
// Le graphe est calculé côté serveur (jobs/deroule.py) ; ce script ne fait que montrer, masquer et surligner.
(function () {
  const racine = document.getElementById("deroule");
  if (!racine) return;
  const details = JSON.parse(document.getElementById("deroule-details").textContent || "{}");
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

  function montrerDetail(svg, noeud) {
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
      const code = /^(Requête|Code|Imports|Condition)/.test(libelle) || /\n|context\.\w|globalMap/.test(valeur) || valeur.length > 90;
      if (code) {
        dd.className = "code";
        valeur.split(/(context\.\w+)/).forEach((morceau, i) => {
          if (i % 2) { const m = document.createElement("mark"); m.className = "ctx"; m.textContent = morceau; dd.append(m); }
          else if (morceau) dd.append(morceau);
        });
      } else dd.textContent = valeur;
      dl.append(dt, dd);
    }
    panneauDetail.replaceChildren();
    const h = document.createElement("h3"); h.textContent = titre;
    panneauDetail.append(h, dl);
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
    if (svg) { surligner(svg, null); svg.querySelectorAll(".choisi").forEach(n => n.classList.remove("choisi")); panneauDetail.innerHTML = videDetail; }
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
