# 2. Carte du banc (Arduino Mega)

## Contenu

- `firmware/` : firmware du banc, version **1.4.2** (`firmware/firmware_banc/firmware_banc.ino`).
  Lire `firmware/LISEZMOI.txt` pour le détail de chaque version.
- `firmware/essai_sur_pc/` : essais du code de la Mega compilés et lancés sur PC (frein, régulation,
  réglages, chien de garde), sans carte.
- `tests_unitaires/` : croquis .ino de test de chaque bloc de la carte, **à venir**.

## Ce que fait le firmware

- Reçoit les commandes de l'interface par USB (115 200 bauds) : `START`, `PAUSE`, `STOP`, `RESET`,
  `SET_SPEED`, `SET_SLOPE`, `SET_FAN`, `SET_CFG`, `GET_CFG`, `SAVE_CFG`, `PING`, `VERSION`.
- Envoie une ligne `DATA;...` avec les mesures : couple, vitesse, puissance, température du frein,
  ventilateurs, frein à hystérésis, régulation de vitesse, état des liaisons.
- Lit le couplemètre DYN-200 en RS-485 et dialogue avec la carte du véhicule sur un second bus RS-485.
- Commande le frein à hystérésis selon la pente demandée, et les ventilateurs selon la température.
- Arrête l'essai si le PC ne répond plus pendant 2 s (chien de garde, version 1.4.2).
- Garde ses 21 réglages en EEPROM.

## Compiler et téléverser

Ouvrir `firmware/firmware_banc/firmware_banc.ino` dans l'IDE Arduino, carte **Arduino Mega 2560**,
puis Téléverser. Les options de compilation sont dans `config.h`.
