"""Mesure la vitesse des modèles Ollama installés sur cette machine.

    python -m homelab.banc                    # tous les modèles
    python -m homelab.banc qwen3:4b           # un seul
    python -m homelab.banc --essais 3

Chaque modèle reçoit la même question. Ollama compte lui-même les tokens lus et
écrits ainsi que le temps passé ; le premier essai, qui charge le modèle, n'est
pas compté. Les résultats s'affichent aussi dans le tableau de bord.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import threading
import time
from pathlib import Path

import psutil

from . import mesures, services
from .tableau import RACINE, lire_config

TEXTE = (
    "Voici les notes d'une réunion : le serveur a été déplacé dans la baie du premier étage, le disque de "
    "sauvegarde a été remplacé, et la mise à jour du pare-feu est prévue jeudi soir. Trois postes n'ont pas encore "
    "reçu la nouvelle configuration réseau. Le responsable demande un point chaque lundi matin. "
)
QUESTION = TEXTE * 4 + "Résume ces notes en cinq phrases, puis propose une liste de vérifications."


class Pic(threading.Thread):
    """Retient la mémoire maximale occupée pendant la mesure."""

    def __init__(self) -> None:
        super().__init__(daemon=True)
        self.valeur, self.temperature = 0.0, None
        self._fin = threading.Event()

    def run(self) -> None:
        while not self._fin.is_set():
            m = psutil.virtual_memory()
            self.valeur = max(self.valeur, (m.total - m.available) / mesures.GIO)
            if (t := mesures.temperature()) is not None:
                self.temperature = max(self.temperature or 0, t)
            self._fin.wait(0.5)

    def arreter(self) -> None:
        self._fin.set()
        self.join()


def vitesse(nombre, duree_ns) -> float | None:
    return round(nombre / (duree_ns / 1e9), 1) if nombre and duree_ns else None


def mesurer(url: str, modele: str, essais: int, tokens: int) -> dict | None:
    def demander(debut: str) -> dict | None:
        # Un début différent à chaque essai : sinon Ollama relit la question
        # depuis sa mémoire et la vitesse de lecture n'a plus de sens.
        return services.lire_json(url + "/api/generate", delai=900, corps={
            "model": modele, "prompt": debut + QUESTION, "stream": False,
            "options": {"num_predict": tokens, "temperature": 0, "seed": 1},
        })

    if demander("Mise en route. ") is None:
        return None
    lectures, generations = [], []
    pic = Pic()
    pic.start()
    try:
        for i in range(essais):
            r = demander(f"Essai numéro {i + 1}. ") or {}
            lectures.append(vitesse(r.get("prompt_eval_count"), r.get("prompt_eval_duration")))
            generations.append(vitesse(r.get("eval_count"), r.get("eval_duration")))
    finally:
        pic.arreter()
    lectures, generations = [v for v in lectures if v], [v for v in generations if v]
    if not generations:
        return None
    return {
        "lecture": round(statistics.median(lectures), 1) if lectures else None,
        "generation": round(statistics.median(generations), 1),
        "ram": round(pic.valeur, 1), "temperature": pic.temperature, "essais": essais,
        "date": time.strftime("%Y-%m-%d"),
    }


def main() -> int:
    p = argparse.ArgumentParser(description="Vitesse des modèles Ollama")
    p.add_argument("modeles", nargs="*", help="noms des modèles (tous par défaut)")
    p.add_argument("--essais", type=int, default=2)
    p.add_argument("--tokens", type=int, default=160, help="longueur de la réponse demandée")
    p.add_argument("--url", help="adresse d'Ollama (celle de config.toml par défaut)")
    a = p.parse_args()

    config = RACINE / "config.toml"
    url = a.url or ((lire_config(config).get("ollama") or {}).get("url") if config.exists() else None)
    url = (url or "http://127.0.0.1:11434").rstrip("/")
    etat = services.ollama(url)
    if etat["etat"] != "ok":
        print(f"Ollama ne répond pas sur {url}. Lancez-le, puis réessayez.")
        return 1
    installes = [m["nom"] for m in etat["modeles"]]
    modeles = a.modeles or installes
    if inconnus := [m for m in modeles if m not in installes]:
        print(f"Modèle absent : {', '.join(inconnus)}\nInstallés : {', '.join(installes) or 'aucun'}")
        return 1
    if not modeles:
        print("Aucun modèle installé. Exemple : ollama pull qwen3:4b")
        return 1

    fichier = RACINE / "data" / "bancs.json"
    fichier.parent.mkdir(exist_ok=True)
    try:
        resultats = json.loads(fichier.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        resultats = {}

    print("| Modèle | Lecture | Génération | Mémoire occupée |\n|---|---|---|---|", flush=True)
    echecs = 0
    for modele in modeles:
        r = mesurer(url, modele, max(1, a.essais), max(16, a.tokens))
        if r is None:
            echecs += 1
            print(f"| {modele} | échec | échec | |", flush=True)
            continue
        print(f"| {modele} | {r['lecture'] or '?'} tok/s | {r['generation']} tok/s | {r['ram']} Gio |", flush=True)
        resultats[modele] = r
        fichier.write_text(json.dumps(resultats, ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
