#!/usr/bin/env python3
"""Lanceur unique pour Linux, macOS et Windows.

Il crée un environnement Python isolé dans .venv, y installe les dépendances de
requirements.txt, prépare les fichiers de configuration, puis démarre le
programme. Rien n'est installé en dehors de ce dossier : le supprimer suffit à
tout désinstaller.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent
ENV = RACINE / ".venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
MINIMUM = (3, 11)
MODULE = "homelab.tableau"
# (modèle fourni, fichier personnel) : copié une seule fois, jamais écrasé.
MODELES = [("config.example.toml", "config.toml")]


def verifier_python() -> None:
    if sys.version_info >= MINIMUM:
        return
    version = ".".join(map(str, sys.version_info[:2]))
    sys.exit(
        f"Python {MINIMUM[0]}.{MINIMUM[1]} ou plus récent est nécessaire (ici : {version}).\n"
        "  Windows : winget install Python.Python.3.13\n"
        "  macOS   : brew install python\n"
        "  Linux   : sudo apt install python3 python3-venv"
    )


def preparer_environnement() -> None:
    exigences = RACINE / "requirements.txt"
    empreinte = hashlib.sha256(exigences.read_bytes()).hexdigest()
    temoin = ENV / ".empreinte"
    if PYTHON.exists() and temoin.exists() and temoin.read_text() == empreinte:
        return

    if not PYTHON.exists():
        print("Création de l'environnement Python (.venv)...", flush=True)
        try:
            subprocess.run([sys.executable, "-m", "venv", str(ENV)], check=True)
        except subprocess.CalledProcessError:
            shutil.rmtree(ENV, ignore_errors=True)
            sys.exit("Échec. Sous Debian ou Ubuntu : sudo apt install python3-venv")

    print("Installation des dépendances...", flush=True)
    commande = [str(PYTHON), "-m", "pip", "install", "--quiet",
                "--disable-pip-version-check", "-r", str(exigences)]
    if subprocess.run(commande).returncode:
        sys.exit("L'installation a échoué : vérifiez la connexion Internet, puis relancez.")
    temoin.write_text(empreinte)


def preparer_configuration() -> None:
    for modele, cible in MODELES:
        source, destination = RACINE / modele, RACINE / cible
        if source.exists() and not destination.exists():
            shutil.copyfile(source, destination)
            print(f"{cible} créé à partir de {modele}")


def main() -> int:
    verifier_python()
    preparer_environnement()
    preparer_configuration()
    # UTF-8 partout : la console Windows afficherait sinon mal les accents.
    environnement = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    try:
        return subprocess.call(
            [str(PYTHON), "-m", MODULE, *sys.argv[1:]], cwd=RACINE, env=environnement
        )
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
