import { $, $$, h, lien, lire, dire, nombre, ilya, etat } from "./base.js";

const PLAGES = { "1h": "1 h", "6h": "6 h", "24h": "24 h", "7j": "7 j", "30j": "30 j" };
const SERIES = [["Processeur", 1], ["Mémoire", 2], ["Disque", 3]];
let plage = "6h";

const pct = (v) => `${nombre(v, 1)} %`;
function taille(octets) {
  if (octets == null) return "–";
  const unites = ["o", "Ko", "Mo", "Go", "To"];
  let i = 0;
  while (octets >= 1000 && i < 4) { octets /= 1000; i++; }
  return `${nombre(octets, octets < 10 && i > 1 ? 1 : 0)} ${unites[i]}`;
}
function duree(depuis) {
  const s = Date.now() / 1000 - depuis;
  const j = Math.floor(s / 86400);
  return j ? `${j} jour${j > 1 ? "s" : ""}` : s > 3600 ? `${Math.floor(s / 3600)} h` : `${Math.max(1, Math.floor(s / 60))} min`;
}

/* --- Chiffres et services --- */

function dessinerEtat(e) {
  document.title = e.titre;
  $("#titre").textContent = e.titre;
  $("#demo").hidden = !e.demo;
  if (!e.systeme) { $("#resume").innerHTML = etat("neutre", "Premier relevé en cours"); return; }
  $("#releve").textContent = `relevé ${ilya(e.releve)}`;

  const s = e.systeme;
  const actifs = e.services.filter((x) => x.etat === "ok").length;
  const pannes = e.services.filter((x) => x.etat === "erreur").length;
  const arretes = e.services.filter((x) => x.etat === "arrete").length;
  $("#resume").innerHTML = pannes ? etat("grave", `${pannes} service${pannes > 1 ? "s" : ""} en erreur`)
    : arretes ? etat("alerte", `${arretes} service${arretes > 1 ? "s" : ""} arrêté${arretes > 1 ? "s" : ""}`)
    : e.services.length ? etat("bon", "Tous les services répondent") : etat("neutre", "Aucun service déclaré");

  $("#chiffres").innerHTML = [
    ["Processeur", pct(s.cpu), `${s.coeurs} cœurs${s.charge == null ? "" : `, charge ${nombre(s.charge, 2)}`}`],
    ["Mémoire", pct(s.ram), `${nombre(s.ram_go, 1)} sur ${nombre(s.ram_total, 1)} Gio`],
    ["Disque", pct(s.disque), `${nombre(s.disque_go)} sur ${nombre(s.disque_total)} Gio`],
    s.temperature == null ? null : ["Température", `${nombre(s.temperature, 1)} °C`, "processeur"],
    ["Services", `${actifs} / ${e.services.length}`, "en ligne"],
    ["Allumé depuis", duree(s.allume_depuis), s.os],
  ].filter(Boolean).map(([nom, valeur, detail]) => `<div><dt>${nom}</dt><dd class="valeur">${h(valeur)}</dd><small>${h(detail)}</small></div>`).join("");

  const etats = { ok: ["bon", "En ligne"], erreur: ["grave", "Erreur"], arrete: ["alerte", "Arrêté"], inconnu: ["neutre", "Non suivi"] };
  const cellule = (nom, valeur) => `<td class="nombre ${valeur === "–" ? "vide-valeur" : ""}" data-nom="${nom}">${valeur}</td>`;
  $("#services").innerHTML = e.services.length ? `<table><thead><tr><th>Service</th><th>État</th><th class="nombre">Réponse</th><th class="nombre">Mémoire</th><th class="nombre">Processeur</th><th class="nombre">Disque</th></tr></thead><tbody>${e.services.map((x) => {
    const url = lien(x.lien);
    return `<tr><td>${url ? `<a href="${url}" target="_blank" rel="noopener noreferrer">${h(x.nom)}</a>` : h(x.nom)}<span class="role">${h(x.role)}</span></td>
      <td>${etat(...etats[x.etat])}<span class="role">${h(x.detail)}</span></td>
      ${cellule("réponse", x.ms == null ? "–" : `${nombre(x.ms)} ms`)}${cellule("mémoire", x.usage ? taille(x.usage.ram) : "–")}
      ${cellule("processeur", x.usage ? pct(x.usage.cpu) : "–")}${cellule("disque", taille(x.disque))}</tr>`;
  }).join("")}</tbody></table>` : `<div class="vide"><h2>Aucun service déclaré</h2><p>Ajoutez un bloc <code>[[services]]</code> dans <code>config.toml</code>, puis relancez.</p></div>`;

  const o = e.ollama;
  $("#bloc-modeles").hidden = !o;
  if (o) {
    $("#etat-ollama").innerHTML = o.etat === "ok" ? etat("bon", "En ligne") : etat("neutre", "Ollama ne répond pas");
    const vitesse = (v) => (v == null ? "–" : `${nombre(v, 1)} tok/s`);
    $("#modeles").innerHTML = o.modeles.length ? `<table><thead><tr><th>Modèle</th><th class="nombre">Taille</th><th class="nombre">Lecture</th><th class="nombre">Génération</th></tr></thead><tbody>${o.modeles.map((m) => {
      const b = e.bancs[m.nom] || {};
      return `<tr><td>${h(m.nom)}<span class="role">${h([m.parametres, m.format, m.charge ? "en mémoire" : ""].filter(Boolean).join(", "))}</span></td><td class="nombre">${taille(m.taille)}</td><td class="nombre">${vitesse(b.lecture)}</td><td class="nombre">${vitesse(b.generation)}</td></tr>`;
    }).join("")}</tbody></table>` : `<p class="discret">${o.etat === "ok" ? "Aucun modèle installé." : "Lancez Ollama, ou passez ollama.actif à false dans config.toml."}</p>`;
  }

  const t = e.tailscale, p = e.pare_feu;
  $("#reseau").innerHTML = `<li><span>Tailscale</span>${t ? etat(t.actif ? "bon" : "alerte", t.actif ? `${t.en_ligne} sur ${t.appareils} appareils en ligne` : "déconnecté") : etat("neutre", "non installé")}</li>
    <li><span>${h(p?.nom || "Pare-feu")}</span>${p ? etat(p.actif ? "bon" : "alerte", p.actif ? "actif" : "inactif") : etat("neutre", "état illisible")}</li>`;
}

/* --- Courbes : une mesure par graphique, même échelle de 0 à 100 % --- */

const L = 400, H = 170, G = 30, D = 6, HT = 8, B = 22;
let donnees = null;

function heure(ts, court = true) {
  const d = new Date(ts * 1000);
  const jour = ["7j", "30j"].includes(plage);
  if (court) return jour ? d.toLocaleDateString("fr-FR", { day: "numeric", month: "short" }) : d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
  return d.toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

function dessinerCourbes() {
  const { points, debut, fin, pas } = donnees;
  const conteneur = $("#courbes");
  const largeur = Math.max(240, conteneur.firstElementChild?.clientWidth || L);
  const hauteur = matchMedia("(max-width: 620px)").matches ? 140 : H;
  const x = (ts) => G + ((ts - debut) / (fin - debut)) * (largeur - G - D);
  const y = (v) => HT + (1 - v / 100) * (hauteur - HT - B);
  conteneur.innerHTML = SERIES.map(([nom, col]) => {
    // Un trou dans les relevés (machine éteinte) coupe la courbe.
    const troncons = [];
    points.forEach((p, i) => {
      if (!i || p[0] - points[i - 1][0] > pas * 3) troncons.push([]);
      troncons.at(-1).push([x(Math.max(p[0], debut)), y(p[col])]);
    });
    const trait = troncons.map((t) => "M" + t.map((p) => p.map((v) => v.toFixed(1)).join(" ")).join("L") + (t.length === 1 ? "h.01" : "")).join("");
    const aire = troncons.filter((t) => t.length > 1).map((t) => `M${t[0][0].toFixed(1)} ${y(0)}L${t.map((p) => p.map((v) => v.toFixed(1)).join(" ")).join("L")}L${t.at(-1)[0].toFixed(1)} ${y(0)}Z`).join("");
    const reperes = [0, 1, 2, 3].map((i) => debut + ((fin - debut) * i) / 3);
    const dernier = points.at(-1);
    return `<figure class="courbe" data-col="${col}"><figcaption><span>${nom}</span><b>${dernier ? pct(dernier[col]) : "–"}</b></figcaption>
      <svg viewBox="0 0 ${largeur} ${hauteur}" role="img" aria-label="${nom}, ${PLAGES[plage]} : ${dernier ? `de ${pct(Math.min(...points.map((p) => p[col])))} à ${pct(Math.max(...points.map((p) => p[col])))}` : "aucun relevé"}">
      ${[0, 50, 100].map((v) => `<line class="grille" x1="${G}" x2="${largeur - D}" y1="${y(v)}" y2="${y(v)}"/><text x="${G - 6}" y="${y(v) + 4}" text-anchor="end">${v}</text>`).join("")}
      ${reperes.map((t, i) => `<text x="${x(t)}" y="${hauteur - 5}" text-anchor="${["start", "middle", "middle", "end"][i]}">${heure(t)}</text>`).join("")}
      <path class="aire" d="${aire}"/><path class="trait" d="${trait}"/><g class="survol"></g></svg></figure>`;
  }).join("");

  const survoler = (ev, svg) => {
    if (!points.length) return;
    const zone = svg.getBoundingClientRect();
    const ts = debut + (((ev.clientX - zone.left) / zone.width) * largeur - G) / (largeur - G - D) * (fin - debut);
    const p = points.reduce((a, b) => (Math.abs(b[0] - ts) < Math.abs(a[0] - ts) ? b : a));
    for (const f of $$(".courbe")) {
      const col = +f.dataset.col, px = x(Math.max(p[0], debut));
      $(".survol", f).innerHTML = `<line class="repere" x1="${px}" x2="${px}" y1="${HT}" y2="${y(0)}"/><circle class="point" cx="${px}" cy="${y(p[col])}" r="5"/>`;
      $("b", f).textContent = `${heure(p[0], false)} : ${pct(p[col])}`;
    }
  };
  const quitter = () => { for (const f of $$(".courbe")) { $(".survol", f).innerHTML = ""; $("b", f).textContent = points.length ? pct(points.at(-1)[+f.dataset.col]) : "–"; } };
  for (const svg of $$(".courbe svg")) {
    svg.addEventListener("pointermove", (ev) => survoler(ev, svg));
    svg.addEventListener("pointerdown", (ev) => survoler(ev, svg));
    svg.addEventListener("pointerleave", quitter);
  }
  $("#valeurs").innerHTML = points.length ? `<table><thead><tr><th>Heure</th>${SERIES.map(([n]) => `<th class="nombre">${n}</th>`).join("")}</tr></thead><tbody>${points.slice(-60).reverse().map((p) => `<tr><td>${heure(p[0], false)}</td>${p.slice(1).map((v) => `<td class="nombre">${pct(v)}</td>`).join("")}</tr>`).join("")}</tbody></table>` : `<p class="discret">Le premier relevé arrive dans quelques secondes.</p>`;
}

async function chargerHistorique() {
  donnees = await lire(`/api/historique?plage=${plage}`);
  if (!$(".courbe:hover")) dessinerCourbes();
}

$("#plages").innerHTML = Object.entries(PLAGES).map(([cle, nom]) => `<button type="button" data-plage="${cle}" aria-pressed="${cle === plage}">${nom}</button>`).join("");
$("#plages").addEventListener("click", (ev) => {
  const b = ev.target.closest("button");
  if (!b) return;
  plage = b.dataset.plage;
  for (const autre of $$("#plages button")) autre.setAttribute("aria-pressed", autre === b);
  chargerHistorique().catch((e) => dire(e.message, true));
});
let redessin;
addEventListener("resize", () => { clearTimeout(redessin); redessin = setTimeout(() => donnees && dessinerCourbes(), 150); });

async function boucle() {
  try { dessinerEtat(await lire("/api/etat")); } catch (e) { $("#resume").innerHTML = etat("grave", e.message); }
}
await boucle();
await chargerHistorique();
dessinerCourbes(); // la largeur réelle n'est connue qu'après le premier dessin
setInterval(() => { if (!document.hidden) boucle(); }, 5000);
setInterval(() => { if (!document.hidden) chargerHistorique().catch(() => {}); }, 30000);
