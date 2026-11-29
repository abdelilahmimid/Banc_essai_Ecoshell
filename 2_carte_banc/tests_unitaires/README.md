# Tests unitaires de la carte du banc

Un croquis par bloc de la carte V2, pour l'Arduino Mega (Outils > Type de carte > Arduino Mega or Mega 2560).
Les tests 1 à 3 parlent à l'interface PC (115 200 bauds, mêmes trames `DATA` que le firmware) ; fermer
le moniteur série avant de cliquer sur **Connecter**.

| Test | Ce qu'il vérifie | Câblage | Bibliothèques |
|---|---|---|---|
| `1_temperature_ventilateurs` | Sonde DS18B20 et ventilateurs : mode automatique (marche au-dessus de la consigne) ou manuel. Commande `DIAG` au moniteur pour le diagnostic de la sonde. | Sonde J8 → D48, relais K1/K2 → D42, 24 V sur J1 | OneWire, DallasTemperature |
| `2_capteur_magnetique` | Contact du frein mécanique (capteur Reed) : `brake_contact=1` frein serré, `0` relâché. | Capteur sur J5 → D3, USB seul | aucune |
| `3_couplemetre` | Couple et vitesse du DYN-200 en Modbus RTU (adresse 1, 19 200 bauds) ; alerte si la liaison est perdue. Couple connu : masse m sur le rouleau → m × 9,81 × 0,080 N·m. | DYN-200 sur J3 → MAX485 → Serial1 (D18/D19), 24 V sur J1 | aucune |
| `4_frein_hysteresis` | Frein à hystérésis piloté au moniteur série (`A 0.47`, `P 3`, `0`, `Z`, `B` balayage) et étalonnage alpha → couple avec le DYN-200. Sans l'interface. | Frein sur J4 (D6/D7, 20 kHz), DYN-200 sur J3, 24 V limité à 1 A | aucune |

**Sécurité du test 4 :** changer alpha seulement quand le rouleau tourne, revenir à 0 avant de l'arrêter,
ne jamais débrancher le frein avec alpha > 0.

Après les tests, téléverser le firmware final (`../firmware/firmware_banc`).
