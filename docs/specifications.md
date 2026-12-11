# Spécifications Minimales des Agents — LexiSiege

Principe appliqué : **« Less is more »** — chaque agent expose uniquement les ports (Inputs/Outputs), attributs et services strictement nécessaires à son rôle.

---

## 1. `GameEngine` (Package : `lexisiege::core`)

Orchestrateur central du jeu : machine à états (`IDLE`, `SOLO_BOSS`, `DUEL_1V1`, `VOCAL_TRAINING`, `GAME_OVER`), arbitrage des dégâts/combos/boucliers et synchronisation des statistiques.

| Catégorie | Nom | Type Ingescape | Description |
|---|---|---|---|
| **Input** | `mode_command` | `STRING` | Commande de contrôle (`"solo"`, `"1v1"`, `"vocal"`, `"stop"`, `"reset"`). |
| **Input** | `p1_word_attempt` | `STRING` | Dernier mot soumis par le Joueur 1 (`word\|elapsed_ms` ou mot brut). |
| **Input** | `p2_word_attempt` | `STRING` | Dernier mot soumis par le Joueur 2 en mode 1vs1. |
| **Input** | `vocal_word_recognized` | `STRING` | Mot transcrit par `VoiceRecognizer` (`word\|confidence\|latency_ms`). |
| **Input** | `chat_feedback` | `STRING` | Mappé depuis `Whiteboard.lastChatMessage` pour capter les commandes `!solo`, `!1v1`, `!vocal`, `!help`. |
| **Output** | `game_state` | `STRING` | État courant (`IDLE`, `SOLO_BOSS`, `DUEL_1V1`, `VOCAL_TRAINING`, `GAME_OVER`). |
| **Output** | `current_word_p1` | `STRING` | Mot cible actif pour P1 (ou mode Solo / Vocal). |
| **Output** | `current_word_p2` | `STRING` | Mot cible actif pour P2 (en mode 1vs1). |
| **Output** | `hud_snapshot_json` | `STRING` | État complet sérialisé en JSON pour le rendu incrémental sur le Whiteboard. |
| **Output** | `wb_title` | `STRING` | Mappé vers `Whiteboard.title`. |
| **Output** | `wb_bg_color` | `STRING` | Mappé vers `Whiteboard.backgroundColor`. |
| **Output** | `wb_chat_msg` | `STRING` | Mappé vers `Whiteboard.chatMessage` (annonces rapides). |
| **Output** | `wb_clear` | `IMPULSION` | Mappé vers `Whiteboard.clear` (réinitialisation du plateau). |
| **Output** | `wb_labels_visible` | `BOOL` | Mappé vers `Whiteboard.labelsVisible` (`false` pendant le jeu). |
| **Attribute** | `difficulty` | `STRING` | Niveau de difficulté (`"easy"`, `"medium"`, `"hard"`). Défaut : `"medium"`. |
| **Attribute** | `combo_threshold` | `INTEGER` | Nombre de mots pour palier de combo majeur. Défaut : `5`. |
| **Attribute** | `base_damage` | `INTEGER` | Dégâts de base d'un mot validé. Défaut : `15`. |
| **Service** | `start_game` | `(mode: STRING, difficulty: STRING)` | Démarre immédiatement une partie dans le mode et la difficulté demandés. |
| **Service** | `stop_game` | `()` | Interrompt la partie en cours et repasse en `IDLE`. |
| **Service** | `submit_word` | `(player_id: STRING, typed_word: STRING, elapsed_ms: INTEGER)` | Soumission explicite par RPC (alternative au flux continu). |

---

## 2. `WordBank` (Package : `lexisiege::data`)

Fournisseur de mots classés par difficulté, avec historique anti-répétition.

| Catégorie | Nom | Type Ingescape | Description |
|---|---|---|---|
| **Input** | `difficulty` | `STRING` | Difficulté active (`"easy"`, `"medium"`, `"hard"`). |
| **Input** | `next_word_trigger` | `IMPULSION` | Déclenche la génération immédiate d'un nouveau mot sur `next_word`. |
| **Output** | `next_word` | `STRING` | Dernier mot tiré. |
| **Output** | `word_weight` | `INTEGER` | Score/poids du mot tiré (basé sur longueur et complexité). |
| **Attribute** | `language` | `STRING` | Langue du dictionnaire (`"fr"`). Défaut : `"fr"`. |
| **Service** | `request_word` | `(player_id: STRING, difficulty: STRING)` → Reply `word_assigned(player_id: STRING, word: STRING, weight: INTEGER)` | Attribue un mot unique à un joueur donné. |

---

## 3. `TypingClient` — instancié en `Player1` / `Player2` (Package : `lexisiege::input`)

Agent de capture clavier côté joueur (interface CLI ou fenêtre Tkinter légère), mesurant le temps de frappe et les fautes.

| Catégorie | Nom | Type Ingescape | Description |
|---|---|---|---|
| **Input** | `target_word` | `STRING` | Mappé depuis `GameEngine.current_word_p1` (ou `p2`). |
| **Input** | `game_state` | `STRING` | Mappé depuis `GameEngine.game_state`. |
| **Output** | `typed_word` | `STRING` | Mappé vers `GameEngine.p1_word_attempt` (ou `p2_word_attempt`). |
| **Output** | `keystroke_error` | `IMPULSION` | Impulsion émise dès qu'un caractère erroné est détecté en temps réel. |
| **Attribute** | `player_id` | `STRING` | Identifiant joueur (`"P1"` ou `"P2"`). Défaut : `"P1"`. |
| **Attribute** | `player_name` | `STRING` | Nom affiché dans l'arène. Défaut : `"Joueur 1"`. |

---

## 4. `WhiteboardRenderer` (Package : `lexisiege::ui`)

Adaptateur graphique dédié : maintient un cache des `elementId` du `Whiteboard` et applique uniquement les mises à jour différentielles (`setStringProperty`, `setDoubleProperty`, `moveTo`, `addShape`, `addText`).

| Catégorie | Nom | Type Ingescape | Description |
|---|---|---|---|
| **Input** | `hud_snapshot_json` | `STRING` | Mappé depuis `GameEngine.hud_snapshot_json`. |
| **Input** | `wb_width` | `INTEGER` | Mappé depuis `Whiteboard.whiteboardWidth`. |
| **Input** | `wb_height` | `INTEGER` | Mappé depuis `Whiteboard.whiteboardHeight`. |
| **Input** | `wb_last_action` | `STRING` | Mappé depuis `Whiteboard.lastAction`. |
| **Input** | `wb_ui_error` | `STRING` | Mappé depuis `Whiteboard.ui_error` (journalisation et récupération). |
| **Output** | `render_status` | `STRING` | État du moteur de rendu (`"READY"`, `"RENDERING"`, `"ERROR"`). |
| **Service** | `force_redraw` | `()` | Reconstruit l'ensemble des éléments graphiques de la scène courante. |
| **Service** | `capture_victory_snapshot` | `()` | Appelle `Whiteboard.snapshot()` pour archiver la victoire. |

---

## 5. `VoiceRecognizer` *(Optionnel)* (Package : `lexisiege::audio`)

Agent d'entrée vocale pour le Mode Vocal (avec mode `--mock` intégré pour les tests sans microphone).

| Catégorie | Nom | Type Ingescape | Description |
|---|---|---|---|
| **Input** | `target_word` | `STRING` | Mappé depuis `GameEngine.current_word_p1`. |
| **Input** | `game_state` | `STRING` | Mappé depuis `GameEngine.game_state` (actif uniquement si `VOCAL_TRAINING`). |
| **Output** | `recognized_word` | `STRING` | Mappé vers `GameEngine.vocal_word_recognized`. |
| **Output** | `speech_confidence` | `DOUBLE` | Indice de confiance de reconnaissance `[0.0 .. 1.0]`. |
| **Output** | `speech_latency_ms` | `INTEGER` | Temps de réaction vocale en millisecondes. |
| **Attribute** | `language` | `STRING` | Code langue (`"fr-FR"`). Défaut : `"fr-FR"`. |
| **Attribute** | `mock_mode` | `BOOL` | Active la simulation clavier/auto pour tests sans micro. Défaut : `false`. |

---

## 6. `Whiteboard` *(Agent fourni — `Whiteboard.exe`)*

- **Inputs utilisés** : `title`, `backgroundColor`, `chatMessage`, `clear`, `labelsVisible`
- **Outputs observés** : `whiteboardWidth`, `whiteboardHeight`, `lastChatMessage`, `lastAction`, `ui_error`
- **Services appelés** : `setTitle`, `setBackgroundColor`, `getWhiteboardSize`, `clear`, `hideLabels`, `chatAs`, `addShape`, `addText`, `moveTo`, `setStringProperty`, `setDoubleProperty`, `remove`, `snapshot`
