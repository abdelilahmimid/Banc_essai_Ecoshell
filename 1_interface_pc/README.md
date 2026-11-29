# Interface du banc d’essai

Application Python / PySide6 : Supervision, Analyse, Paramètres, Historique et Aide.

## Installation et lancement

Python 3.11 est utilisé avec l’environnement virtuel `.venv` du projet.

```powershell
.\.venv\Scripts\Activate.ps1
python main.py
```

Dans VS Code : **F5** ou **Ctrl+Maj+B** lance l’interface avec `.venv`.
Sans activation : `.\.venv\Scripts\python.exe main.py`.

Pour recréer l’environnement sur un autre poste :

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Organisation

- `communication/` : protocole, transport série et réglages de la Mega.
- `configuration/` : modèles des réglages, plages et chemins.
- `services/` : connexion, essais, surveillance et consultation des essais.
- `storage/` : sauvegarde JSON, archives et export CSV.
- `interface/` : vues, composants, dialogues, graphes, thèmes et traductions
  (les morceaux de la page Supervision sont dans `interface/pages/supervision/`).
- `tests/` : tests automatiques, dont un essai complet avec une fausse Mega.
- `assets/` : images et icônes utilisées par l’interface.

## Données à conserver

- `config/` : réglages de l’opérateur et historique des modifications.
- `historique/` : essais archivés, mesures, journal et notes.
- `exports/` : fichiers CSV exportés.

Les paramètres PC s’appliquent à l’interface. Les paramètres Mega suivent
le protocole de la carte et les contrôles de synchronisation avant l’essai.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pip install pytest
.\.venv\Scripts\python.exe -m pytest tests
```

`tests/fake_mega.py` imite la Mega (firmware 1.4.1 / 1.4.2) : l'interface est
essayée sans carte (connexion, version, mesures hors essai, arrêt par la carte).

## Firmware conseillé

Firmware **1.4.2** (`Conception industrielle\firmware_banc_v1_4_2`) : la Mega arrête
l'essai si le PC ne lui envoie plus rien pendant 2 s. L'interface envoie un PING
toutes les 0,5 s pour la maintenir.
