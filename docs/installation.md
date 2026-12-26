# Installer un petit serveur d'IA local

Notes d'installation d'un serveur personnel : un Dell OptiPlex 7040 d'occasion (Intel Core i5-6500, 8 Go de RAM, aucune carte graphique) sous Debian 13. Tout tourne sur le processeur. Les commandes sont pour Debian et Ubuntu ; les adresses sont des exemples.

## 1. Fermer le réseau avant d'ajouter des services

Aucun service n'est exposé sur Internet. On y accède par [Tailscale](https://tailscale.com), un réseau privé entre ses propres appareils.

```sh
curl -fsSL https://tailscale.com/install.sh -o tailscale.sh
less tailscale.sh          # lire avant d'exécuter
sudo sh tailscale.sh && sudo tailscale up

sudo ufw default deny incoming
sudo ufw allow in on tailscale0
sudo ufw allow from 192.0.2.0/24 to any port 22 proto tcp   # secours depuis le réseau local
sudo ufw enable
```

Remplacez `192.0.2.0/24` par votre réseau local, sinon vous perdez l'accès de secours. Gardez une session SSH ouverte pendant l'activation du pare-feu.

## 2. Ollama, pour faire tourner les modèles

```sh
curl -fsSL https://ollama.com/install.sh -o ollama.sh
less ollama.sh
sudo sh ollama.sh
sudo systemctl edit ollama
```

Avec 8 Go de RAM, un seul modèle doit rester en mémoire, et pas trop longtemps :

```ini
[Service]
Environment="OLLAMA_HOST=127.0.0.1:11434"
Environment="OLLAMA_MAX_LOADED_MODELS=1"
Environment="OLLAMA_KEEP_ALIVE=5m"
```

```sh
sudo systemctl restart ollama
ollama pull qwen3:4b
```

## 3. Open WebUI, pour discuter depuis un navigateur

Il s'installe dans son propre dossier et avec son propre utilisateur, sans Docker. Il demande Python 3.11 alors que Debian 13 fournit la version 3.13 : [uv](https://docs.astral.sh/uv/) télécharge la bonne. `--torch-backend cpu` évite plusieurs gigaoctets de bibliothèques pour cartes graphiques.

```sh
curl -LsSf https://astral.sh/uv/install.sh -o uv.sh
less uv.sh
sudo env UV_INSTALL_DIR=/usr/local/bin sh uv.sh

sudo useradd --system --home /opt/open-webui --create-home openwebui
sudo -u openwebui -H uv venv --python 3.11 /opt/open-webui/venv
sudo -u openwebui -H uv pip install --python /opt/open-webui/venv/bin/python --torch-backend cpu open-webui
```

Le service écoute sur l'adresse Tailscale de la machine, que donne `tailscale ip -4`. Ici, `100.64.0.10` est un exemple. Fichier `/etc/systemd/system/open-webui.service` :

```ini
[Unit]
Description=Open WebUI
After=network-online.target tailscaled.service ollama.service

[Service]
User=openwebui
WorkingDirectory=/opt/open-webui
Environment="DATA_DIR=/opt/open-webui/data"
Environment="OLLAMA_BASE_URL=http://127.0.0.1:11434"
ExecStart=/opt/open-webui/venv/bin/open-webui serve --host 100.64.0.10 --port 3000
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```sh
sudo systemctl enable --now open-webui
```

Sur une machine lente, coupez dans les réglages la génération automatique des titres, des étiquettes et des suggestions : chacune relance le modèle après chaque réponse.

## 4. Kiwix, pour lire Wikipédia hors ligne

```sh
sudo apt install kiwix-tools
```

Les fichiers `.zim` sont sur [download.kiwix.org](https://download.kiwix.org/zim/wikipedia/). La version française complète avec images pèse 55 Go : vérifiez la place disponible, puis la somme de contrôle fournie à côté du fichier.

```sh
kiwix-serve --address 100.64.0.10 --port 8080 /srv/kiwix/wikipedia_fr_all_maxi.zim
```

## 5. Le tableau de bord

```sh
./lancer.sh --sans-navigateur --hote 100.64.0.10
```

Dans `config.toml`, remplacez aussi `127.0.0.1` par cette adresse pour Open WebUI et Kiwix.

## Annuler

```sh
sudo systemctl disable --now open-webui ollama
sudo rm /etc/systemd/system/open-webui.service
sudo rm -r /opt/open-webui && sudo userdel openwebui
```
