# Banc d'essai Ecoshell

Banc d'essai à rouleau pour le prototype électrique de l'équipe Shell Eco-marathon de la Henallux.
Le véhicule est posé sur un rouleau. Un frein à hystérésis simule la pente, un couplemètre mesure
le couple et la vitesse, et une interface PC pilote l'essai et enregistre les mesures.

![Supervision pendant un essai](1_interface_pc/docs/captures/02_supervision.png)

## Les trois parties

| Dossier | Contenu | État |
|---|---|---|
| [`1_interface_pc`](1_interface_pc) | Interface de supervision Windows (Python, PySide6) : commande du banc, graphes en direct, analyse et comparaison des essais, réglages de la carte, historique | Version 1.0 |
| [`2_carte_banc`](2_carte_banc) | Arduino Mega de la carte du banc : couplemètre DYN-200, frein à hystérésis, ventilation, liaison RS-485 avec le véhicule, liaison USB avec le PC | Firmware 1.4.2 ; tests unitaires .ino à venir |
| [`3_carte_vehicule`](3_carte_vehicule) | Carte contrôleur moteur du véhicule (dsPIC) | Test de vitesse puis code final à venir |

```
PC (interface) ──USB──> Arduino Mega (carte du banc) ──RS-485──> dsPIC (carte du véhicule)
      ▲                        │
      └──── mesures (DATA) ────┘   couplemètre, frein, température, ventilateurs
```

## Captures de l'interface

| | |
|---|---|
| ![Checklist avant essai](1_interface_pc/docs/captures/01_checklist.png) | ![Analyse d'un essai](1_interface_pc/docs/captures/04_analyse.png) |
| Checklist opérateur avant l'essai | Analyse : consigne et mesure, inspection |
| ![Comparer deux essais](1_interface_pc/docs/captures/05_comparer_essais.png) | ![Paramètres](1_interface_pc/docs/captures/06_parametres.png) |
| Comparaison de deux essais archivés | Réglages de la carte du banc et de l'interface |

Les captures sont faites avec une fausse carte (`1_interface_pc/tests/fake_mega.py`), pas sur le banc réel.

## Télécharger l'interface

Le programme Windows `Banc_testV1.0.exe` est dans les
[Releases](https://github.com/abdelilahmimid/Banc_essai_Ecoshell/releases) : un seul fichier, sans installation.

## Auteur et contexte

Projet de l'équipe Shell Eco-marathon de la Henallux.
Interface PC et firmware de la carte du banc : Abdelilah Mimid.
Une partie du code a été écrite avec l'aide d'assistants IA (Codex, Claude) ; les choix, les essais
sur le banc et la validation sont faits par l'auteur.

Les photos de l'équipe et les logos de l'école et de la compétition ne sont pas publiés ici :
l'interface affiche des images neutres à la place.
