# Tests unitaires de la carte du banc

Un croquis par bloc de la carte V2, pour l'Arduino Mega (Outils > Type de carte > Arduino Mega or Mega 2560).
Les tests parlent à l'interface PC (115 200 bauds, mêmes trames `DATA` que le firmware) ; fermer
le moniteur série avant de cliquer sur **Connecter**.

| Test | Ce qu'il vérifie | Câblage | Bibliothèques |
|---|---|---|---|
| `1_temperature_ventilateurs` | Sonde DS18B20 et ventilateurs, **mode automatique et manuel dans le même .ino** : automatique = marche au-dessus de la consigne (`SET_FAN:AUTO`) ; manuel = Marche / Arrêt depuis l'interface (`SET_FAN:ON`, `SET_FAN:OFF`). Commande `DIAG` au moniteur pour le diagnostic de la sonde. | Sonde J8 → D48, relais K1/K2 → D42, 24 V sur J1 | OneWire, DallasTemperature |
| `2_capteur_magnetique` | Contact du frein mécanique (capteur Reed) : `brake_contact=1` frein serré, `0` relâché. | Capteur sur J5 → D3, USB seul | aucune |
| `3_couplemetre` | Couple et vitesse du DYN-200 en Modbus RTU (adresse 1, 19 200 bauds) ; alerte si la liaison est perdue. Couple connu : masse m sur le rouleau → m × 9,81 × 0,080 N·m. | DYN-200 sur J3 → MAX485 → Serial1 (D18/D19), 24 V sur J1 | aucune |

Après les tests, téléverser le firmware final (`../firmware/firmware_banc`).
