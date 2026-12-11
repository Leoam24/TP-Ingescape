# Architecture Technique — LexiSiege

## 1. Vue d'ensemble (Système de Systèmes Ingescape v4)

L'application **LexiSiege** repose sur une architecture décentralisée en 6 agents Ingescape communicant via ZeroMQ (découverte UDP / port `5670`), supervisée et modélisée dans **Ingescape Circle v4**.

```mermaid
flowchart LR
    P1["Player1 (TypingClient)"] -->|typed_word| GE["GameEngine"]
    P2["Player2 (TypingClient)"] -->|typed_word| GE
    VR["VoiceRecognizer (Optionnel)"] -->|recognized_word| GE
    WB["Whiteboard (Fourni)"] -->|lastChatMessage| GE

    GE <-->|"service: request_word / word_assigned"| WBK["WordBank"]

    GE -->|hud_snapshot_json| WBR["WhiteboardRenderer"]
    GE -->|"title, bgColor, chatMessage, clear, labelsVisible"| WB

    WB -->|"whiteboardWidth, whiteboardHeight, lastAction, ui_error"| WBR
    WBR -->|"services: addShape, addText, setString/DoubleProperty, chatAs, snapshot"| WB

    GE -->|current_word_p1 / game_state| P1
    GE -->|current_word_p2 / game_state| P2
    GE -->|current_word_p1 / game_state| VR
```

## 2. Choix des Mécanismes de Communication Ingescape

Conformément au cours Ingescape, nous distinguons deux paradigmes :

1. **Data-Flow PUB/SUB (Mappings Outputs → Inputs)** pour les états continus et flux asynchrones :
   - Diffusion de `game_state`, `current_word_p1`, `current_word_p2`, `hud_snapshot_json`.
   - Liaison directe vers les inputs natifs du `Whiteboard` (`title`, `backgroundColor`, `chatMessage`, `clear`, `labelsVisible`).
   - Remontée des soumissions joueurs (`typed_word`, `recognized_word`) et du chat (`lastChatMessage`).
2. **Services RPC (`igs.service_call`)** pour les actions transactionnelles et le pilotage fin du canvas :
   - `GameEngine` → `WordBank.request_word(player_id, difficulty)` pour obtenir un mot garanti sans collision entre P1 et P2.
   - `WhiteboardRenderer` → `Whiteboard.addShape(...)`, `addText(...)`, `setStringProperty(...)`, `setDoubleProperty(...)`, `moveTo(...)`, `chatAs(...)`, `snapshot()`.

## 3. Flux Séquence par Mode de Jeu

### Mode Solo (Combat de Boss) & Mode Vocal
```mermaid
sequenceDiagram
    participant U as Joueur (Player1 / VoiceRecognizer)
    participant GE as GameEngine
    participant WBK as WordBank
    participant WBR as WhiteboardRenderer
    participant WB as Whiteboard

    U->>GE: "!solo" (via chat Whiteboard) ou start_game("solo", "medium")
    GE->>WBK: service request_word("P1", "medium")
    WBK-->>GE: reply word_assigned("P1", "forgeron", 8)
    GE->>U: current_word_p1 = "forgeron"
    GE->>WBR: hud_snapshot_json (boss_hp=300, streak=0)
    WBR->>WB: addShape / addText (barre Boss, mot cible, combo)
    U->>GE: p1_word_attempt = "forgeron|1120"
    GE->>GE: Calcul dégâts (base * combo_mult), WPM, combo++
    GE->>WBR: hud_snapshot_json (boss_hp=285, streak=1)
    WBR->>WB: setDoubleProperty(boss_bar, "width", new_w) + setStringProperty(word, "text", ...)
```

### Mode 1vs1 (Bataille de Châteaux)
- Chaque joueur (`Player1` et `Player2`) possède son propre mot cible (`current_word_p1`, `current_word_p2`), son propre château (`250 PV`) et une jauge de bouclier.
- À chaque mot validé : attaque directe du château adverse (`-15` à `-45` PV selon combo) ; tous les 3 mots d'affilée, le joueur gagne `+15` de bouclier défensif.
- Le mode fonctionne aussi bien sur une seule machine (2 terminaux) que sur deux postes distincts du réseau local grâce à la découverte ZeroMQ d'Ingescape.

## 4. Mise en Page Adaptative sur le Whiteboard

`WhiteboardRenderer` adapte dynamiquement les coordonnées à `whiteboardWidth` et `whiteboardHeight` (référence `800 x 600`) :

- **Bandeau supérieur (y = 20..80)** : Titre du mode, difficulté, chronomètre, WPM & Précision.
- **Zone centrale haute (y = 100..260)** :
  - *Solo / Vocal* : Avatar géométrique du Boss (rectangle/ellipse composés) + barre de PV dynamique + badge Combo (`x1`..`x4`).
  - *1vs1* : Château Joueur 1 (gauche, bleu) vs Château Joueur 2 (droite, rouge) avec tours, barres de PV et boucliers.
- **Zone centrale basse (y = 300..440)** : Carte du mot cible à frapper/prononcer (`addShape` fond sombre + `addText` grand format) et retour visuel immédiat (vert = validé, rouge = faute).
- **Panneau droit (natif Whiteboard)** : Journal de combat en temps réel via `chatMessage` et `chatAs("Arbitre", ...)` + commandes interactives (`!solo`, `!1v1`, `!vocal`, `!stop`).
