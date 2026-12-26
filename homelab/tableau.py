"""Tableau de bord d'un serveur personnel.

    python -m homelab.tableau            # cette machine
    python -m homelab.tableau --demo     # une machine imaginaire
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import threading
import time
import tomllib
from pathlib import Path

import psutil

from . import mesures, services
from .demo import Demo
from .serveur import Erreur, Tableau

RACINE = Path(__file__).resolve().parent.parent
log = logging.getLogger("homelab")

SONDE = 10          # secondes entre deux relevés
RESEAU = 60         # Tailscale et pare-feu changent rarement
TAILLES = 15 * 60   # mesurer un dossier sollicite le disque


def lire_config(chemin: Path) -> dict:
    try:
        cfg = tomllib.loads(chemin.read_text(encoding="utf-8"))
    except FileNotFoundError:
        sys.exit(f"Configuration absente : {chemin}\nCopiez config.example.toml en config.toml, ou lancez lancer.py.")
    except tomllib.TOMLDecodeError as e:
        sys.exit(f"{chemin.name} est mal écrit : {e}")
    for i, s in enumerate(cfg.get("services") or [], 1):
        if not str(s.get("nom") or "").strip():
            sys.exit(f"{chemin.name} : le service n° {i} n'a pas de nom.")
    return cfg


class Releveur:
    """Mesure en tâche de fond. La page lit le dernier relevé, sans attendre."""

    def __init__(self, cfg: dict, dossier: Path):
        historique = cfg.get("historique") or {}
        self.cfg = cfg
        self.services = cfg.get("services") or []
        self.periode = max(10, int(historique.get("intervalle", 60)))
        self.historique = mesures.Historique(dossier / "historique.db", int(historique.get("jours", 30)))
        self.bancs = dossier / "bancs.json"
        self.releve: dict = {}
        self._lot: list[tuple] = []
        self._prochain = 0.0
        self._tailles: dict = {}
        self._reseau: dict = {"tailscale": None, "pare_feu": None}
        self._fin = threading.Event()
        self._fils: list[threading.Thread] = []

    def demarrer(self) -> None:
        # psutil compare deux instants : sans ce premier appel suivi d'une
        # pause, le relevé initial afficherait un processeur à 0 %.
        psutil.cpu_percent(interval=None)
        time.sleep(0.5)
        for nom, tache, periode in (
            ("releve", self.relever, SONDE),
            ("reseau", self._lire_reseau, RESEAU), ("tailles", self._mesurer_tailles, TAILLES),
        ):
            fil = threading.Thread(target=self._boucle, args=(tache, periode), name=nom, daemon=True)
            fil.start()
            self._fils.append(fil)

    def arreter(self) -> None:
        self._fin.set()
        for fil in self._fils:
            fil.join(5)

    def _boucle(self, tache, periode: float) -> None:
        while not self._fin.is_set():
            try:
                tache()
            except Exception:  # noqa: BLE001 - une mesure ratée ne doit pas arrêter les suivantes
                log.exception("mesure impossible")
            self._fin.wait(periode)

    def relever(self) -> None:
        options = self.cfg.get("ollama") or {}
        etat = {
            "systeme": mesures.systeme(),
            "services": services.relever(self.services, self._tailles),
            "ollama": services.ollama(options.get("url", "http://127.0.0.1:11434")) if options.get("actif") else None,
            "releve": time.time(),
        }
        # L'historique d'abord : un relevé affiché a toujours son point.
        self._noter(etat["systeme"])
        self.releve = etat

    def _noter(self, s: dict) -> None:
        """Un point d'historique est la moyenne des relevés depuis le précédent."""
        self._lot.append((s["cpu"], s["ram"], s["disque"]))
        if time.time() >= self._prochain:
            self.historique.ajouter(*(round(sum(v) / len(v), 1) for v in zip(*self._lot)))
            self._lot.clear()
            self._prochain = time.time() + self.periode - 1

    def _lire_reseau(self) -> None:
        self._reseau = {"tailscale": services.tailscale(), "pare_feu": services.pare_feu()}

    def _mesurer_tailles(self) -> None:
        for dossier in {s["dossier"] for s in self.services if s.get("dossier")}:
            self._tailles[dossier] = services.taille(dossier)

    def etat(self) -> dict:
        try:
            bancs = json.loads(self.bancs.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            bancs = {}
        return {"titre": self.cfg.get("titre") or "Mon serveur", "demo": False, **self.releve,
                **self._reseau, "bancs": bancs}


def construire(source) -> Tableau:
    def historique(a: dict) -> dict:
        plage = a.get("plage", "6h")
        if plage not in mesures.PLAGES:
            raise Erreur("Durée inconnue.")
        return source.historique.lire(plage)

    return Tableau(RACINE / "web", lire={"/api/etat": lambda _: source.etat(), "/api/historique": historique})


def main() -> None:
    p = argparse.ArgumentParser(description="Tableau de bord d'un serveur personnel")
    p.add_argument("--demo", action="store_true", help="montre une machine imaginaire")
    p.add_argument("--port", type=int, default=9500)
    p.add_argument("--hote", default="127.0.0.1", help="adresse d'écoute (cette machine seule par défaut)")
    p.add_argument("--sans-navigateur", action="store_true", help="n'ouvre pas le navigateur")
    p.add_argument("--config", type=Path, default=RACINE / "config.toml")
    a = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")

    cfg = {} if a.demo else lire_config(a.config)
    source = Demo(RACINE / "data" / "demo") if a.demo else Releveur(cfg, RACINE / "data")
    tableau = construire(source)
    tableau.hotes.update(str(nom).lower() for nom in cfg.get("noms") or [])
    source.demarrer()
    try:
        tableau.servir(a.hote, a.port, navigateur=not a.sans_navigateur)
    finally:
        source.arreter()


if __name__ == "__main__":
    main()
