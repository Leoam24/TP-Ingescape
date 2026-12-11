# Exigences Système — LexiSiege

Ce document définit les exigences traçables du système distribué **LexiSiege**, conformément aux bonnes pratiques d'ingénierie système du cours Ingescape (UPSSITECH).

## 1. Exigences Fonctionnelles (Modes de Jeu)

| ID | Priorité | Exigence | Critère d'acceptation |
|---|---|---|---|
| `REQ-FUNC-01` | Haute | Le système doit permettre de démarrer une partie dans l'un des trois modes : `solo` (Combat de Boss), `1v1` (Bataille de Châteaux) ou `vocal` (Entraînement à l'Oral). | La commande `!solo`, `!1v1`, `!vocal` (chat Whiteboard) ou le service `start_game(mode, difficulty)` fait passer `GameEngine` dans l'état correspondant. |
| `REQ-FUNC-02` | Haute | En mode **Solo (Combat de Boss)**, la saisie exacte du mot cible inflige des dégâts au boss proportionnels aux dégâts de base et au multiplicateur de combo. | Le PV du boss diminue de `base_damage * combo_multiplier` à chaque mot validé sans erreur ; victoire lorsque `boss_hp == 0`. |
| `REQ-FUNC-03` | Haute | En mode **Solo**, l'enchaînement de réussites consécutives sans erreur augmente le combo (`x1` → `x2` à 3 mots, `x3` à 5 mots, `x4` à 10 mots) ; toute faute réinitialise le combo à 0 et déclenche une contre-attaque du boss. | Après 5 mots corrects d'affilée, `combo_multiplier == 3`. Une erreur remet `streak = 0` et réduit les PV du joueur. |
| `REQ-FUNC-04` | Haute | En mode **1vs1 (Bataille de Châteaux)**, deux joueurs (`P1` et `P2`) s'affrontent en temps réel : chaque mot validé inflige des dégâts au château adverse et une série de 3 mots renforce son propre bouclier. | Les attaques de `P1` réduisent `p2_castle_hp` et inversement ; le premier château à `0` PV déclare l'adversaire vainqueur. |
| `REQ-FUNC-05` | Moyenne | En mode **Vocal (Entraînement à l'Oral, facultatif)**, l'agent `VoiceRecognizer` capture la parole (ou simule en mode `--mock`), évalue la correspondance phonétique/lexicale et calcule la fluidité (mots/min, confiance). | Un mot prononcé reconnu avec un score de confiance >= `0.5` valide la cible et met à jour le score de fluidité. |
| `REQ-FUNC-06` | Moyenne | Le système doit calculer en continu la vitesse de frappe (`WPM`), la précision (`%`) et fournir des mots sans répétition immédiate selon le niveau (`easy`, `medium`, `hard`). | `WordBank` ne renvoie jamais deux fois le même mot consécutivement et adapte la longueur/complexité à `difficulty`. |

## 2. Exigences d'Intégration Whiteboard

| ID | Priorité | Exigence | Éléments Whiteboard utilisés |
|---|---|---|---|
| `REQ-WB-01` | Haute | Le système doit piloter l'aspect global du Whiteboard via ses **inputs** mappés (`title`, `backgroundColor`, `chatMessage`, `clear`, `labelsVisible`). | Inputs : `title`, `backgroundColor`, `chatMessage`, `clear`, `labelsVisible`. |
| `REQ-WB-02` | Haute | Le système doit observer les **outputs** du Whiteboard (`whiteboardWidth`, `whiteboardHeight`, `lastChatMessage`, `lastAction`, `ui_error`) pour adapter la mise en page et traiter les commandes chat. | Outputs : `whiteboardWidth`, `whiteboardHeight`, `lastChatMessage`, `lastAction`, `ui_error`. |
| `REQ-WB-03` | Haute | L'affichage de l'arène (barres de vie, châteaux/boss, mot cible, jauge de combo, statistiques) doit exploiter les **services** graphiques du Whiteboard de manière incrémentale (sans clignotement). | Services : `addShape`, `addText`, `moveTo`, `setStringProperty`, `setDoubleProperty`, `remove`, `hideLabels`. |
| `REQ-WB-04` | Moyenne | Les événements clés (début de manche, combo critique, dégâts, victoire) doivent être annoncés dans le chat du Whiteboard et capturés en fin de partie. | Services : `chatAs`, `setTitle`, `setBackgroundColor`, `getWhiteboardSize`, `snapshot`. |

## 3. Exigences d'Architecture et de Robustesse

| ID | Priorité | Exigence | Critère d'acceptation |
|---|---|---|---|
| `REQ-SYS-01` | Haute | L'application doit être découpée en agents Ingescape indépendants communicant via ZeroMQ (mappings PUB/SUB + services RPC). | Au moins 4 agents applicatifs distincts (`GameEngine`, `WordBank`, `TypingClient`, `WhiteboardRenderer`) + `Whiteboard` (+ `VoiceRecognizer` optionnel). |
| `REQ-SYS-02` | Haute | Le système doit rester fonctionnel si l'agent optionnel `VoiceRecognizer` est absent. | Le démarrage et l'exécution des modes `solo` et `1v1` réussissent sans erreur lorsque `VoiceRecognizer` n'est pas lancé. |
| `REQ-SYS-03` | Moyenne | Les entrées malformées (mots vides, mode inconnu, JSON invalide, commande chat non reconnue) doivent être ignorées proprement avec journalisation sans arrêt d'agent. | Aucun crash sur entrée vide, commande `!unknown` ou `hud_snapshot_json` corrompu. |
| `REQ-SYS-04` | Haute | Chaque exigence doit être vérifiée par des tests unitaires automatisés et des scripts V&V Ingescape (`.igsscript`). | 100 % des exigences `REQ-*` couvertes dans `tests/traceability.md`. |
