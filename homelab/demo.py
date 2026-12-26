"""Machine imaginaire pour la démonstration. Rien n'est mesuré ni contacté."""
from __future__ import annotations

import math
import random
import time
from pathlib import Path

from .mesures import Historique

GO = 10 ** 9
SERVICES = [
    ("Open WebUI", "Discuter avec les modèles depuis un navigateur", "ok", 14, "HTTP 200", 742e6, 1.2, 6.1 * GO),
    ("Kiwix", "Wikipédia et documentation hors ligne", "ok", 4, "HTTP 200", 58e6, 0.1, 55.4 * GO),
    ("Sauvegardes", "Copie chiffrée chaque nuit", "ok", 7, "HTTP 200", 121e6, 0.3, 18.2 * GO),
    ("Photos", "Galerie de la famille", "erreur", 212, "HTTP 502", 310e6, 0.0, 41.7 * GO),
    ("SSH", "Administration à distance", "ok", 1, "port 22 ouvert", 9e6, 0.0, None),
    ("Laboratoire", "Allumé à la demande", "arrete", None, "connexion refusée", None, None, 3.4 * GO),
]
MODELES = [
    ("qwen3:4b", 2.6 * GO, "4.0B", True, 38.0, 5.9, 3.6),
    ("qwen2.5-coder:3b", 1.9 * GO, "3.1B", False, 49.0, 7.7, 2.6),
    ("qwen2.5-coder:7b", 4.7 * GO, "7.6B", False, 29.0, 3.5, 5.2),
]


def activite(ts: float, alea: random.Random) -> tuple[int, float, float, float]:
    """Une journée plausible : calme la nuit, sauvegarde à 3 h, usage le soir."""
    local = time.localtime(ts)
    heure = local.tm_hour + local.tm_min / 60
    soir = math.exp(-((heure - 20.5) ** 2) / 5)
    midi = math.exp(-((heure - 12.5) ** 2) / 3)
    nuit = 1.0 if 3 <= heure < 3.6 else 0.0
    cpu = 4 + 46 * soir * alea.uniform(0.4, 1.2) + 18 * midi * alea.uniform(0.3, 1.1) + 55 * nuit + alea.uniform(-1.5, 3)
    ram = 34 + 33 * soir + 12 * midi + 9 * nuit + alea.uniform(-1.2, 1.2)
    disque = 61 + 5 * (ts % (30 * 86400)) / (30 * 86400)
    return int(ts), round(min(98, max(1, cpu)), 1), round(ram, 1), round(disque, 1)


class Demo:
    def __init__(self, dossier: Path):
        self.alea = random.Random(5)
        fichier = dossier / "historique.db"
        for reste in dossier.glob("historique.db*"):
            reste.unlink()
        self.historique = Historique(fichier)
        fin = int(time.time())
        self.historique.ajouter_lot([activite(t, self.alea) for t in range(fin - 30 * 86400 + 60, fin, 180)])
        self.historique.ajouter_lot([activite(t, self.alea) for t in range(fin - 21600, fin, 60)])

    def demarrer(self) -> None:
        pass

    def arreter(self) -> None:
        pass

    def etat(self) -> dict:
        maintenant = time.time()
        _, cpu, ram, disque = activite(maintenant, self.alea)
        return {
            "titre": "Serveur de démonstration", "demo": True, "releve": maintenant,
            "systeme": {
                "cpu": cpu, "coeurs": 4, "charge": round(cpu / 25, 2), "ram": ram, "ram_go": round(ram * 0.077, 1),
                "ram_total": 7.7, "disque": disque, "disque_go": round(disque * 2.33), "disque_total": 233,
                "temperature": round(34 + cpu / 4, 1), "allume_depuis": maintenant - 19 * 86400 - 7000,
                "os": "Linux x86_64",
            },
            "services": [
                {"nom": n, "role": r, "lien": "", "etat": e, "ms": ms, "detail": d,
                 "usage": None if m is None else {"ram": m, "cpu": c, "nombre": 1}, "disque": t}
                for n, r, e, ms, d, m, c, t in SERVICES
            ],
            "ollama": {"etat": "ok", "modeles": [
                {"nom": n, "taille": t, "parametres": p, "format": "Q4_K_M", "charge": c} for n, t, p, c, *_ in MODELES
            ]},
            "bancs": {n: {"lecture": l, "generation": g, "ram": r} for n, _, _, _, l, g, r in MODELES},
            "tailscale": {"actif": True, "appareils": 4, "en_ligne": 3},
            "pare_feu": {"nom": "ufw", "actif": True},
        }
