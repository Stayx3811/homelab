# homelab

[![Tests](https://github.com/Stayx3811/homelab/actions/workflows/tests.yml/badge.svg)](https://github.com/Stayx3811/homelab/actions/workflows/tests.yml)

Tableau de bord d'un serveur personnel : charge de la machine sur 30 jours, état de chaque service, modèles d'IA installés avec Ollama. C'est la version publique de celui que j'utilise sur un petit PC de bureau transformé en serveur ; son installation est décrite dans [docs/installation.md](docs/installation.md).

Fonctionne sous Linux, macOS et Windows.

![Tableau de bord : chiffres clés, courbes sur 24 heures et liste des services](docs/tableau.webp)

## Lancer

Il faut [Python 3.11](https://www.python.org/downloads/) ou plus récent.

```sh
git clone https://github.com/Stayx3811/homelab.git
cd homelab
```

| Système | Démonstration, avec une machine imaginaire | Votre machine |
|---|---|---|
| Linux | `./lancer.sh --demo` | `./lancer.sh` |
| macOS | `./lancer.sh --demo` | `./lancer.sh`, ou double-clic sur `lancer.command` |
| Windows | `lancer.bat --demo` | `lancer.bat`, ou double-clic dessus |

La page s'ouvre sur `http://127.0.0.1:9500/`. Ctrl+C dans le terminal arrête tout.

Le premier lancement crée un dossier `.venv` avec une seule dépendance, `psutil`, et copie `config.example.toml` en `config.toml`. Pour désinstaller, supprimez le dossier.

## Déclarer ses services

Un bloc par service dans `config.toml`, puis on relance :

```toml
[[services]]
nom = "Open WebUI"
role = "Discuter avec les modèles depuis un navigateur"
url = "http://127.0.0.1:3000/"     # page à interroger
processus = "open-webui"           # pour sa mémoire et son processeur
dossier = "/opt/open-webui"        # pour sa taille sur le disque
```

`port = "127.0.0.1:22"` remplace `url` pour un service sans page web, et `conteneur = "nom"` remplace `processus` pour un conteneur Docker. Seul `nom` est obligatoire.

| État | Signification |
|---|---|
| En ligne | le service répond, même s'il demande un mot de passe |
| Erreur | il répond avec un code 500 ou plus |
| Arrêté | connexion refusée, ou aucune réponse en 3 secondes |

## Lire la page

- les chiffres du haut et les services sont relevés toutes les 10 secondes, un point d'historique est gardé chaque minute
- les courbes couvrent de 1 heure à 30 jours ; passer la souris ou le doigt donne la valeur exacte aux trois courbes à la fois
- un trou dans une courbe correspond à une machine éteinte
- la partie réseau indique si le pare-feu est actif et combien d'appareils Tailscale sont en ligne, sans afficher leurs noms

Une information que le système ne donne pas est marquée d'un tiret. C'est le cas de la température sous macOS et Windows, ou de la mémoire d'un service lancé par un autre utilisateur.

## Mesurer ses modèles

```sh
.venv/bin/python -m homelab.banc
```

Sous Windows : `.venv\Scripts\python -m homelab.banc`. Le programme mesure la vitesse de lecture et de génération de chaque modèle Ollama installé. Mes résultats sur un Core i5 de 2015, sans carte graphique : [docs/mesures.md](docs/mesures.md).

## Y accéder depuis un autre appareil

La page n'a pas de mot de passe et n'écoute que sur la machine. Pour l'ouvrir ailleurs, passez par un réseau privé comme [Tailscale](https://tailscale.com), en écoutant sur l'adresse que donne `tailscale ip -4` :

```sh
./lancer.sh --sans-navigateur --hote 100.64.0.10
```

Pour utiliser un nom à la place de l'adresse, ajoutez-le à la ligne `noms` de `config.toml`. N'exposez pas cette page sur Internet.

Pour un démarrage automatique : `services/homelab.service` sous Linux, `services/homelab.plist` sous macOS, avec le mode d'emploi en tête de fichier. Sous Windows, dans le dossier du projet :

```bat
schtasks /Create /TN homelab /SC ONLOGON /TR "\"%CD%\lancer.bat\" --sans-navigateur"
```

## Sécurité

Le programme lit et n'agit sur rien : aucune route ne permet d'arrêter, de lancer ou de modifier un service. Il ne demande jamais les droits d'administrateur. Le serveur refuse tout nom d'hôte inconnu, ce qui bloque les pages web qui tenteraient de l'interroger depuis votre navigateur.

## Télécharger sans Git

Le `.zip` de la [dernière version](https://github.com/Stayx3811/homelab/releases/latest) contient tout le projet. Il a été analysé par VirusTotal, sans aucune détection : [voir le rapport](https://www.virustotal.com/gui/file/742d677c2051bfaee59eb23fddff8c5bc8a6dfbf7384fa081cf18f74509983ab).

Le système peut quand même demander une confirmation, car les lanceurs ne sont pas signés :

- Windows : « Informations complémentaires », puis « Exécuter quand même »
- macOS : ouvrir le Terminal dans le dossier et taper `./lancer.sh`

## Développement

```sh
.venv/bin/python -m unittest discover -s tests
```

GitHub rejoue les tests sous Linux, macOS et Windows avec Python 3.11 et 3.13, puis démarre le vrai lanceur de chaque système.

```text
homelab/mesures.py    processeur, mémoire, disque et historique SQLite
homelab/services.py   état des services, Docker, Ollama, Tailscale, pare-feu
homelab/banc.py       vitesse des modèles
homelab/tableau.py    relevés en tâche de fond et serveur local
web/                  la page
```

## Licence

Code sous licence [MIT](LICENSE). Polices sous licence OFL et icônes Lucide sous licence ISC, voir `web/licences/`.
