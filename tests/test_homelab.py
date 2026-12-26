"""Mesures, services, historique, démonstration et serveur local."""
from __future__ import annotations

import contextlib
import http.client
import io
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from homelab import banc, mesures, services  # noqa: E402
from homelab.demo import Demo  # noqa: E402
from homelab.tableau import Releveur, construire, lire_config  # noqa: E402

SECONDE = 10 ** 9


class FauxServeur:
    """Petit serveur qui imite des services et l'API d'Ollama."""

    def __init__(self):
        class G(BaseHTTPRequestHandler):
            def repondre(self):
                if n := int(self.headers.get("Content-Length") or 0):
                    self.rfile.read(n)
                reponses = {
                    "/ok": (200, {}), "/prive": (401, {}), "/panne": (503, {}),
                    "/api/tags": (200, {"models": [
                        {"name": "b:1", "size": 5, "details": {"parameter_size": "1B", "quantization_level": "Q4"}},
                        {"name": "a:1", "size": 7}]}),
                    "/api/ps": (200, {"models": [{"name": "b:1"}]}),
                    "/api/generate": (200, {"prompt_eval_count": 200, "prompt_eval_duration": 4 * SECONDE,
                                            "eval_count": 60, "eval_duration": 10 * SECONDE}),
                }
                code, corps = reponses.get(self.path, (302, {}))
                corps = json.dumps(corps).encode()
                self.send_response(code)
                if code == 302:
                    self.send_header("Location", "/panne")
                self.send_header("Content-Length", str(len(corps)))
                self.end_headers()
                self.wfile.write(corps)

            do_GET = do_POST = repondre

            def log_message(self, *_):
                pass

        self.serveur = ThreadingHTTPServer(("127.0.0.1", 0), G)
        self.port = self.serveur.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.serveur.serve_forever, daemon=True).start()

    def fermer(self):
        self.serveur.shutdown()
        self.serveur.server_close()


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dossier = Path(temp.name)
        self.faux = FauxServeur()
        self.addCleanup(self.faux.fermer)


class Services(Base):
    def test_etats(self):
        url = self.faux.url
        for chemin, attendu in (("/ok", "ok"), ("/prive", "ok"), ("/redirige", "ok"), ("/panne", "erreur")):
            with self.subTest(chemin):
                self.assertEqual(services.sonder({"url": url + chemin})["etat"], attendu)
        self.assertEqual(services.sonder({"port": f"127.0.0.1:{self.faux.port}"})["etat"], "ok")
        self.assertEqual(services.sonder({})["etat"], "inconnu")
        self.assertEqual(services.sonder({"port": "127.0.0.1:abc"})["etat"], "arrete")
        self.assertEqual(services.sonder({"url": "pas une adresse"})["etat"], "arrete")

    def test_service_arrete(self):
        port = self.faux.port
        self.faux.fermer()
        self.assertEqual(services.sonder({"url": f"http://127.0.0.1:{port}/"})["etat"], "arrete")
        self.assertEqual(services.sonder({"port": f"127.0.0.1:{port}"})["etat"], "arrete")

    def test_processus(self):
        mot = "homelab-essai-7319"
        enfant = subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()", mot], stdin=subprocess.PIPE)
        try:
            trouve = services.processus([mot])
            self.assertIn(mot, trouve)
            self.assertGreater(trouve[mot]["ram"], 1_000_000)
            self.assertEqual(services.processus(["introuvable-7319x"]), {})
        finally:
            enfant.stdin.close()
            enfant.wait(10)

    def test_tailles(self):
        (self.dossier / "a").mkdir()
        (self.dossier / "a" / "f").write_bytes(b"x" * 1500)
        (self.dossier / "g").write_bytes(b"x" * 500)
        self.assertEqual(services.taille(str(self.dossier)), 2000)
        self.assertEqual(services.taille(str(self.dossier / "g")), 500)
        self.assertIsNone(services.taille(str(self.dossier / "absent")))
        self.assertEqual(services.octets("1.5GiB"), int(1.5 * 1024 ** 3))
        self.assertIsNone(services.octets("--"))

    def test_ollama(self):
        etat = services.ollama(self.faux.url)
        self.assertEqual([(m["nom"], m["charge"]) for m in etat["modeles"]], [("b:1", True), ("a:1", False)])
        self.faux.fermer()
        self.assertEqual(services.ollama(self.faux.url)["etat"], "arrete")

    def test_reseau_sans_erreur(self):
        """Selon la machine, une valeur ou None, mais jamais d'exception."""
        for lu in (services.tailscale(), services.pare_feu()):
            self.assertTrue(lu is None or isinstance(lu["actif"], bool))


class Mesures(Base):
    def test_systeme(self):
        s = mesures.systeme()
        for cle in ("cpu", "ram", "disque"):
            self.assertTrue(0 <= s[cle] <= 100, f"{cle} = {s[cle]}")
        self.assertGreater(s["disque_total"], 0)

    def test_historique(self):
        h = mesures.Historique(self.dossier / "h.db", jours=2)
        maintenant = time.time()
        h.ajouter(10, 20, 30, maintenant - 5 * 86400)
        for i in range(20):
            h.ajouter(i, 50, 60, maintenant - i * 60)
        # Le relevé d'il y a cinq jours dépasse la durée de conservation.
        self.assertGreaterEqual(h.lire("30j")["points"][0][0], maintenant - 86400)
        points = h.lire("1h")["points"]
        self.assertGreaterEqual(len(points), 19)
        self.assertEqual(points, sorted(points))


class Banc(Base):
    def test_mesure(self):
        with mock.patch.object(banc, "RACINE", self.dossier), \
                mock.patch.object(sys, "argv", ["banc", "b:1", "--url", self.faux.url]), \
                contextlib.redirect_stdout(io.StringIO()) as sortie:
            self.assertEqual(banc.main(), 0)
        self.assertIn("50.0 tok/s | 6.0 tok/s", sortie.getvalue())
        self.assertEqual(json.loads((self.dossier / "data/bancs.json").read_text("utf-8"))["b:1"]["generation"], 6.0)


class Page(Base):
    def lancer(self, source):
        tableau = construire(source)
        serveur = tableau.ouvrir("127.0.0.1", 0)
        threading.Thread(target=serveur.serve_forever, daemon=True).start()
        self.addCleanup(serveur.server_close)
        self.addCleanup(serveur.shutdown)
        self.port = serveur.server_address[1]
        return tableau

    def lire(self, chemin, **entetes):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", chemin, headers=entetes)
        r = c.getresponse()
        corps = r.read()
        c.close()
        return r.status, corps

    def test_demonstration(self):
        tableau = self.lancer(Demo(self.dossier))
        etat = json.loads(self.lire("/api/etat")[1])
        self.assertTrue(etat["demo"])
        self.assertEqual(len(etat["services"]), 6)
        for plage in mesures.PLAGES:
            with self.subTest(plage):
                self.assertGreater(len(json.loads(self.lire(f"/api/historique?plage={plage}")[1])["points"]), 50)
        self.assertEqual(self.lire("/api/historique?plage=1an")[0], 400)
        self.assertEqual(self.lire("/api/etat", Host="site-inconnu.test")[0], 421)
        tableau.hotes.add("serveur.exemple.test")
        self.assertEqual(self.lire("/api/etat", Host="serveur.exemple.test:9500")[0], 200)
        for fichier in ("", "app.js", "app.css", "base.js", "icone.svg"):
            self.assertEqual(self.lire("/" + fichier)[0], 200)
        self.assertEqual(self.lire("/../config.example.toml")[0], 404)

    def test_releve_reel(self):
        cfg = {"titre": "Essai", "ollama": {"actif": True, "url": self.faux.url}, "services": [
            {"nom": "Page", "url": self.faux.url + "/ok", "dossier": str(self.dossier)},
            {"nom": "Panne", "url": self.faux.url + "/panne"}]}
        source = Releveur(cfg, self.dossier)
        self.lancer(source)
        source.demarrer()
        self.addCleanup(source.arreter)
        fin = time.time() + 15
        while not source.releve and time.time() < fin:
            time.sleep(0.05)
        etat = json.loads(self.lire("/api/etat")[1])
        self.assertEqual([s["etat"] for s in etat["services"]], ["ok", "erreur"])
        self.assertEqual(len(etat["ollama"]["modeles"]), 2)
        self.assertEqual(len(source.historique.lire("1h")["points"]), 1)
        source.arreter()


class Configuration(unittest.TestCase):
    def test_exemple(self):
        cfg = lire_config(RACINE / "config.example.toml")
        self.assertEqual([s["nom"] for s in cfg["services"]], ["Open WebUI", "Kiwix", "SSH"])

    def test_erreurs_lisibles(self):
        with tempfile.TemporaryDirectory() as d:
            for contenu in ("titre = ", "[[services]]\nrole = 'x'"):
                fichier = Path(d) / "config.toml"
                fichier.write_text(contenu, encoding="utf-8")
                with self.subTest(contenu), self.assertRaises(SystemExit) as e:
                    lire_config(fichier)
                self.assertIn("config.toml", str(e.exception))


if __name__ == "__main__":
    unittest.main()
