"""État des services : réponse, mémoire, processeur, taille sur le disque.

Tout est en lecture seule et sans droits d'administrateur. Une information
indisponible vaut None, et la page l'écrit au lieu d'inventer un zéro.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psutil

DELAI = 3.0
# Un terminal où l'on a tapé le nom du service n'est pas le service.
TERMINAUX = {"sh", "bash", "zsh", "dash", "fish", "tmux", "tmux: server", "screen", "ssh", "sshd", "sudo",
             "cmd.exe", "powershell.exe", "pwsh.exe", "pwsh", "conhost.exe"}


class _SansRedirection(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


# Ni proxy ni redirection : on veut savoir si CE service répond.
_OUVREUR = urllib.request.build_opener(urllib.request.ProxyHandler({}), _SansRedirection)


def lire_json(url: str, *, corps: dict | None = None, delai: float = DELAI) -> dict | None:
    demande = urllib.request.Request(
        url, json.dumps(corps).encode() if corps is not None else None, {"Content-Type": "application/json"}
    )
    try:
        with _OUVREUR.open(demande, timeout=delai) as reponse:
            contenu = json.loads(reponse.read())
            return contenu if isinstance(contenu, dict) else None
    except (OSError, ValueError):
        return None


def sonder(service: dict) -> dict:
    """{'etat': 'ok'|'erreur'|'arrete'|'inconnu', 'ms': int|None, 'detail': str}"""
    debut = time.perf_counter()

    def resultat(etat: str, detail: str) -> dict:
        ms = round((time.perf_counter() - debut) * 1000) if etat != "arrete" else None
        return {"etat": etat, "ms": ms, "detail": detail}

    if url := service.get("url"):
        try:
            with _OUVREUR.open(urllib.request.Request(url, headers={"User-Agent": "homelab"}), timeout=DELAI) as r:
                return resultat("ok", f"HTTP {r.status}")
        except urllib.error.HTTPError as e:
            e.close()
            # 401, 403, 302 : le service est bien là, il demande autre chose.
            return resultat("erreur" if e.code >= 500 else "ok", f"HTTP {e.code}")
        except (TimeoutError, socket.timeout):
            return resultat("arrete", "aucune réponse en 3 s")
        except (OSError, ValueError) as e:
            raison = getattr(e, "reason", e)
            if isinstance(raison, (TimeoutError, socket.timeout)):
                return resultat("arrete", "aucune réponse en 3 s")
            return resultat("arrete", "connexion refusée" if isinstance(raison, ConnectionRefusedError) else "injoignable")

    if port := service.get("port"):
        hote, _, numero = str(port).rpartition(":")
        try:
            with socket.create_connection((hote or "127.0.0.1", int(numero)), timeout=DELAI):
                return resultat("ok", f"port {numero} ouvert")
        except ConnectionRefusedError:
            return resultat("arrete", f"port {numero} fermé")
        except (OSError, ValueError, OverflowError):
            return resultat("arrete", "injoignable")
    return {"etat": "inconnu", "ms": None, "detail": "rien à interroger"}


def processus(mots: list[str]) -> dict[str, dict]:
    """Mémoire et processeur additionnés pour chaque mot cherché."""
    totaux: dict[str, dict] = {}
    if not mots:
        return totaux
    moi = os.getpid()
    # process_iter garde les objets d'un appel à l'autre : cpu_percent mesure
    # donc bien l'activité depuis le relevé précédent.
    for p in psutil.process_iter(["name", "cmdline"]):
        if p.pid == moi or (p.info["name"] or "").lower().lstrip("-") in TERMINAUX:
            continue
        commande = " ".join([p.info["name"] or "", *(p.info["cmdline"] or [])]).lower()
        for mot in mots:
            if mot.lower() in commande:
                try:
                    with p.oneshot():
                        ram, cpu = p.memory_info().rss, p.cpu_percent(interval=None)
                except psutil.Error:
                    continue
                t = totaux.setdefault(mot, {"ram": 0, "cpu": 0.0, "nombre": 0})
                t["ram"] += ram
                t["cpu"] = round(t["cpu"] + cpu, 1)
                t["nombre"] += 1
    return totaux


def executer(*commande: str, delai: float = 6) -> str | None:
    programme = shutil.which(commande[0])
    if not programme:
        return None
    try:
        r = subprocess.run([programme, *commande[1:]], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=delai, stdin=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


UNITES = {"b": 1, "kb": 1e3, "mb": 1e6, "gb": 1e9, "kib": 1024, "mib": 1024 ** 2, "gib": 1024 ** 3}


def octets(texte: str) -> int | None:
    """« 512.3MiB » -> nombre d'octets."""
    texte = texte.strip().lower()
    nombre = texte.rstrip("abcdefghijklmnopqrstuvwxyz ")
    try:
        return int(float(nombre) * UNITES[texte[len(nombre):].strip()])
    except (ValueError, KeyError):
        return None


def conteneurs(noms: list[str]) -> dict[str, dict]:
    if not noms:
        return {}
    sortie = executer("docker", "stats", "--no-stream", "--format", "{{json .}}", *noms, delai=10)
    resultat = {}
    for ligne in (sortie or "").splitlines():
        try:
            d = json.loads(ligne)
            resultat[d["Name"]] = {
                "cpu": float(d["CPUPerc"].rstrip("%")), "ram": octets(d["MemUsage"].split("/")[0]), "nombre": 1,
            }
        except (ValueError, KeyError):
            continue
    return resultat


def taille(dossier: str) -> int | None:
    """Taille d'un dossier ou d'un fichier. None s'il est absent ou illisible."""
    chemin = Path(dossier).expanduser()
    try:
        if chemin.is_file():
            return chemin.stat().st_size
        if not chemin.is_dir():
            return None
    except OSError:
        return None
    total, limite = 0, time.monotonic() + 20
    for base, _, fichiers in os.walk(chemin):
        for nom in fichiers:
            try:
                total += os.lstat(os.path.join(base, nom)).st_size
            except OSError:
                continue
        if time.monotonic() > limite:
            return None
    return total


def ollama(url: str) -> dict:
    """Modèles installés et modèles en mémoire."""
    installes = lire_json(url.rstrip("/") + "/api/tags")
    if installes is None:
        return {"etat": "arrete", "modeles": []}
    charges = {m.get("name") for m in (lire_json(url.rstrip("/") + "/api/ps") or {}).get("models") or []}
    modeles = [
        {
            "nom": m.get("name", "?"),
            "taille": m.get("size"),
            "parametres": (m.get("details") or {}).get("parameter_size", ""),
            "format": (m.get("details") or {}).get("quantization_level", ""),
            "charge": m.get("name") in charges,
        }
        for m in installes.get("models") or []
    ]
    return {"etat": "ok", "modeles": sorted(modeles, key=lambda m: (not m["charge"], m["nom"]))}


def tailscale() -> dict | None:
    """Nombre d'appareils du réseau Tailscale. Leurs noms ne sont pas affichés."""
    programme = "tailscale"
    mac = "/Applications/Tailscale.app/Contents/MacOS/Tailscale"
    if not shutil.which(programme) and os.path.exists(mac):
        programme = mac
    sortie = executer(programme, "status", "--json")
    if sortie is None:
        return None
    try:
        d = json.loads(sortie)
    except ValueError:
        return None
    pairs = list((d.get("Peer") or {}).values())
    return {"actif": d.get("BackendState") == "Running", "appareils": len(pairs),
            "en_ligne": sum(1 for p in pairs if p.get("Online"))}


def pare_feu() -> dict | None:
    """Le pare-feu du système est-il actif ? None si on ne peut pas le savoir."""
    systeme = platform.system()
    if systeme == "Darwin":
        sortie = executer("/usr/libexec/ApplicationFirewall/socketfilterfw", "--getglobalstate")
        return None if sortie is None else {"nom": "Pare-feu macOS", "actif": "State = 0" not in sortie and "disabled" not in sortie}
    if systeme == "Windows":
        sortie = executer("powershell", "-NoProfile", "-Command",
                          "@(Get-NetFirewallProfile | ForEach-Object { [int]($_.Enabled -eq 'True') }) -join ','", delai=20)
        valeurs = (sortie or "").strip()
        return {"nom": "Pare-feu Windows", "actif": "0" not in valeurs} if valeurs else None
    try:
        # ufw.conf est lisible par tous, contrairement à la commande ufw.
        lignes = Path("/etc/ufw/ufw.conf").read_text(encoding="utf-8").lower().splitlines()
        return {"nom": "ufw", "actif": "enabled=yes" in [l.replace(" ", "") for l in lignes]}
    except OSError:
        pass
    sortie = executer("systemctl", "is-active", "firewalld")
    return {"nom": "firewalld", "actif": True} if sortie and sortie.strip() == "active" else None


def relever(services: list[dict], tailles: dict[str, int | None]) -> list[dict]:
    """État complet de chaque service, sondé en parallèle."""
    if not services:
        return []
    with ThreadPoolExecutor(max_workers=min(16, len(services) + 2)) as pool:
        sondes = list(pool.map(sonder, services))
        par_mot = processus([s["processus"] for s in services if s.get("processus")])
        par_conteneur = conteneurs([s["conteneur"] for s in services if s.get("conteneur")])
    return [
        {
            "nom": s["nom"], "role": s.get("role", ""), "lien": s.get("lien") or s.get("url") or "",
            **sonde,
            "usage": par_conteneur.get(s.get("conteneur")) or par_mot.get(s.get("processus")),
            "disque": tailles.get(s.get("dossier")),
        }
        for s, sonde in zip(services, sondes)
    ]
