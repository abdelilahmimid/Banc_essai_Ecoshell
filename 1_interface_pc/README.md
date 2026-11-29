# 1. Interface PC du banc d'essai

Application Windows en Python / PySide6. Elle pilote la carte du banc par USB, affiche les mesures
en direct, archive chaque essai et permet de les analyser et de les comparer.

![Supervision](docs/captures/02_supervision.png)

## Pages

- **Checklist** : 7 confirmations de l'opérateur avant de lancer l'interface.
- **Supervision** : 10 mesures en cartes, graphes « Bilan mécanique » et « Électrique et puissance »,
  commande de la vitesse et de la pente, journal et messages d'état.
- **Analyse** : tableau des données, consigne et mesure, comparaison de deux essais ;
  graphes zoomables à la molette.
- **Paramètres** : réglages envoyés à la carte du banc (vérifiés et relus) et réglages du PC.
- **Historique** : essais archivés, notes, export CSV.
- **Aide** : procédure, code couleurs, raccourcis. Thème clair ou foncé, français ou anglais.

Toutes les captures sont dans [`docs/captures`](docs/captures).

## Lancer depuis le code

Python 3.11 :

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

## Tests

```powershell
.\.venv\Scripts\python.exe -m pip install pytest
.\.venv\Scripts\python.exe -m pytest tests
```

`tests/fake_mega.py` imite la carte du banc : connexion, version, mesures et arrêt par la carte
sont essayés sans matériel.

## Construire le programme Windows

- Un seul fichier à partager, sans installation : double-clic sur
  `packaging\construire_exe_unique.bat` → `dist_installateur\Banc_testV<version>.exe`.
- Installateur avec raccourcis (Inno Setup 6 requis) : `packaging\construire.bat`.

Le numéro de version est dans `configuration/version.py`.

## Organisation

- `communication/` : protocole série et réglages de la carte.
- `configuration/` : réglages, plages, chemins, version.
- `services/` : connexion, essais, surveillance, analyse.
- `storage/` : archives JSON et CSV, export.
- `interface/` : pages, composants, graphes, thèmes, traductions.
- `tests/` : tests automatiques avec une fausse carte.
- `packaging/` : construction du .exe.

## Données

En développement, `config/`, `historique/` et `exports/` sont créés dans ce dossier.
Avec le .exe, ils sont dans **Documents\Banc d'essai**. Ils ne sont jamais publiés sur GitHub.

Les photos de l'équipe et les logos vont dans `assets/prive/` (non publié) ; sans eux,
l'interface affiche les images neutres de `assets/`.

## Carte du banc

Firmware conseillé : **1.4.2** ([`../2_carte_banc/firmware`](../2_carte_banc/firmware)).
La carte arrête l'essai si le PC ne lui envoie plus rien pendant 2 s ; l'interface envoie un PING
toutes les 0,5 s.
