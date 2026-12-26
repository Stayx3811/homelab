# Vitesse des modèles sur un processeur de 2015

Mesures faites le 22 décembre 2026 sur le serveur décrit dans [installation.md](installation.md) : Intel Core i5-6500, 8 Go de DDR4-2133 en simple canal, aucune carte graphique. Ollama 0.40.25, contexte de 4 096 tokens, modèles au format Q4_K_M.

| Modèle | Lecture | Génération | Mémoire occupée | Température |
|---|---|---|---|---|
| Qwen2.5-Coder 3B | 43 à 56 tok/s | 7,5 à 7,9 tok/s | 2,6 Gio | 36 °C |
| Qwen3 4B Instruct | 34 à 43 tok/s | 5,7 à 6,0 tok/s | 3,6 Gio | 49 °C |
| WhiteRabbitNeo V3 7B | 22 à 65 tok/s | 3,4 à 3,5 tok/s | 5,3 Gio | 53 °C |
| Qwen2.5-Coder 7B | 19 à 39 tok/s | 3,4 à 3,5 tok/s | 5,2 Gio | 52 °C |

Les Qwen sont des variantes communautaires, dites « abliterated ». La mémoire est celle de toute la machine au plus haut ; pour Qwen3 4B, elle a été relevée juste après le test.

À 3,5 tokens par seconde, une réponse de 300 mots prend environ deux minutes. Sur cette machine, un modèle de 3 à 4 milliards de paramètres est donc le bon compromis pour discuter ; ceux de 7 milliards conviennent aux questions qu'on laisse tourner. La mémoire en simple canal est probablement la première limite : ajouter une seconde barrette identique double le débit théorique.

## Refaire les mesures

```sh
.venv/bin/python -m homelab.banc                 # tous les modèles installés
.venv/bin/python -m homelab.banc qwen3:4b --essais 3
```

Le programme pose la même question à chaque modèle, ignore le premier essai (il charge le modèle) et garde la médiane des suivants. Il affiche un tableau Markdown, et les vitesses apparaissent dans le tableau de bord.

## Problème rencontré

Sur un réseau en IPv6 avec NAT64, `ollama pull hf.co/...` échoue : le nom court renvoie vers des adresses `64:ff9b::` qu'Ollama refuse. `ollama pull huggingface.co/...` fonctionne. Autre solution : télécharger le fichier `.gguf` avec `curl`, comparer son empreinte SHA-256 à celle de Hugging Face, puis `ollama create NOM -f Modelfile`.
