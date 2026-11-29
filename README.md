# Banc d'essai Ecoshell

Banc d'essai à rouleau pour le prototype électrique Shell Eco-marathon de la Henallux.
Le PC pilote l'essai, la carte du banc mesure et freine, la carte du véhicule suit la consigne.

![Supervision](1_interface_pc/docs/captures/02_supervision.png)

| Partie | Contenu |
|---|---|
| [1_interface_pc](1_interface_pc) | Interface Windows (Python, PySide6) |
| [2_carte_banc](2_carte_banc) | Firmware Arduino Mega 1.4.2 (tests .ino à venir) |
| [3_carte_vehicule](3_carte_vehicule) | Code du dsPIC (à venir) |

## Installer l'interface (Windows)

1. Télécharger `Banc_testV1.0.exe` dans les [Releases](https://github.com/abdelilahmimid/Banc_essai_Ecoshell/releases).
2. Double-cliquer dessus. Rien à installer.
3. Si Windows affiche « Windows a protégé votre ordinateur » : **Informations complémentaires** → **Exécuter quand même**.
4. Brancher la carte du banc en USB, cocher la checklist, puis **Connecter** et choisir le port COM.

Les réglages et les essais sont enregistrés dans **Documents\Banc d'essai**.

Auteur : Abdelilah Mimid, avec l'aide d'assistants IA (Codex, Claude).
