"""Mesures de la machine : processeur, mémoire, disque, et leur historique."""
from __future__ import annotations

import os
import platform
import sqlite3
import time
from pathlib import Path

import psutil

# plage -> (durée, largeur d'un point), en secondes
PLAGES = {
    "1h": (3600, 60),
    "6h": (6 * 3600, 120),
    "24h": (86400, 600),
    "7j": (7 * 86400, 3600),
    "30j": (30 * 86400, 4 * 3600),
}
GIO = 1024 ** 3
RACINE_DISQUE = Path(os.environ.get("SystemDrive", "C:") + "\\") if os.name == "nt" else Path("/")


def disque() -> tuple[float, int, int]:
    """(pourcentage, occupé, total).

    Sous macOS, « / » est un volume système presque vide : la place réellement
    occupée se lit sur le volume des données.
    """
    donnees = Path("/System/Volumes/Data")
    u = psutil.disk_usage(str(donnees if platform.system() == "Darwin" and donnees.exists() else RACINE_DISQUE))
    return u.percent, u.used, u.total


def temperature() -> float | None:
    """Température du processeur, là où le système la donne (Linux surtout)."""
    lire = getattr(psutil, "sensors_temperatures", None)
    if not lire:
        return None
    try:
        capteurs = lire()
    except (OSError, RuntimeError):
        return None
    for nom in ("coretemp", "k10temp", "zenpower", "cpu_thermal", "acpitz"):
        valeurs = [c.current for c in capteurs.get(nom, []) if c.current and c.current > 0]
        if valeurs:
            return round(max(valeurs), 1)
    return None


def systeme() -> dict:
    memoire = psutil.virtual_memory()
    pct, occupe, total = disque()
    return {
        "cpu": round(psutil.cpu_percent(interval=None), 1),
        "coeurs": psutil.cpu_count() or 1,
        "charge": round(psutil.getloadavg()[0], 2) if hasattr(psutil, "getloadavg") else None,
        "ram": round(memoire.percent, 1),
        "ram_go": round((memoire.total - memoire.available) / GIO, 1),
        "ram_total": round(memoire.total / GIO, 1),
        "disque": round(pct, 1),
        "disque_go": round(occupe / GIO),
        "disque_total": round(total / GIO),
        "temperature": temperature(),
        "allume_depuis": psutil.boot_time(),
        "os": f"{platform.system().replace('Darwin', 'macOS')} {platform.machine()}",
    }


class Historique:
    """Relevés réguliers dans une base SQLite, effacés après quelques semaines."""

    def __init__(self, chemin: Path, jours: int = 30):
        chemin.parent.mkdir(parents=True, exist_ok=True)
        self.chemin, self.jours = chemin, jours
        with _base(chemin) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE IF NOT EXISTS releves (ts INTEGER PRIMARY KEY, cpu REAL, ram REAL, disque REAL)")

    def ajouter(self, cpu: float, ram: float, disque: float, ts: float | None = None) -> None:
        self.ajouter_lot([(int(ts or time.time()), cpu, ram, disque)])

    def ajouter_lot(self, lignes: list[tuple]) -> None:
        with _base(self.chemin) as db:
            db.executemany("INSERT OR REPLACE INTO releves VALUES (?,?,?,?)", lignes)
            db.execute("DELETE FROM releves WHERE ts<?", (time.time() - self.jours * 86400,))

    def lire(self, plage: str) -> dict:
        duree, pas = PLAGES[plage]
        fin = int(time.time())
        with _base(self.chemin) as db:
            points = db.execute(
                "SELECT ts/?*?, ROUND(AVG(cpu),1), ROUND(AVG(ram),1), ROUND(AVG(disque),1) "
                "FROM releves WHERE ts>=? GROUP BY ts/? ORDER BY 1",
                (pas, pas, fin - duree, pas),
            ).fetchall()
        return {"debut": fin - duree, "fin": fin, "pas": pas, "points": points}


class _base:
    """Connexion courte, toujours refermée : indispensable sous Windows."""

    def __init__(self, chemin: Path):
        self.db = sqlite3.connect(chemin, timeout=10)

    def __enter__(self) -> sqlite3.Connection:
        return self.db

    def __exit__(self, genre, *_) -> None:
        try:
            self.db.commit() if genre is None else self.db.rollback()
        finally:
            self.db.close()
