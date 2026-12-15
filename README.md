# LexiSiege — Jeu de Frappe & d'Expression Orale sur Ingescape v4

Application distribuée développée avec **Ingescape Circle v4** et son agent **Whiteboard**, combinant rapidité de frappe au clavier, précision et aisance orale autour de trois modes de jeu.

---

## 1. Modes de jeu

| Mode | Commande chat | Mécanique principale | Condition de fin |
|---|---|---|---|
| **Solo — Combat de Boss** | `!solo [easy\|medium\|hard]` | Taper les mots sans faute pour infliger des dégâts. Paliers de combo (`x2` à 3 mots, `x3` à 5, `x4` à 10) ; toute erreur brise le combo et déclenche une contre-attaque du boss (`-12 PV`). | PV du Boss à `0` (Victoire) ou PV Joueur à `0` (Défaite). |
| **1vs1 — Bataille de Châteaux** | `!1v1 [easy\|medium\|hard]` | Duel temps réel entre `Player1` et `Player2` (local ou sur deux PC via ZeroMQ). Chaque mot validé attaque le château adverse (`250 PV`) ; 3 réussites d'affilée ajoutent `+15` de bouclier. | Premier château adverse détruit (`0 PV`). |
| **Vocal — Entraînement Oral** *(facultatif)* | `!vocal [easy\|medium\|hard]` | Prononcer les mots affichés le plus clairement et rapidement possible via `VoiceRecognizer` (ou mode `--mock` sans micro). Mesure WPM, confiance ASR et progression. | Objectif de mots prononcés atteint. |

---

## 2. Architecture Multi-Agents (Ingescape v4)

Le système applique une séparation stricte entre logique métier, dictionnaire, capture joueur, rendu Whiteboard et reconnaissance vocale :

```mermaid
flowchart LR
    P1["Player1 (TypingClient)"] -->|typed_word| GE["GameEngine"]
    P2["Player2 (TypingClient)"] -->|typed_word| GE
    VR["VoiceRecognizer (Optionnel)"] -->|recognized_word| GE
    WB["Whiteboard (Fourni)"] -->|lastChatMessage| GE

    GE <-->|"RPC: request_word / word_assigned"| WBK["WordBank"]
    GE -->|hud_snapshot_json| WBR["WhiteboardRenderer"]
    GE -->|"title, backgroundColor, chatMessage, clear, labelsVisible"| WB
    WB -->|"whiteboardWidth, whiteboardHeight, lastAction, ui_error"| WBR
    WBR -->|"RPC: addShape, addText, set*Property, moveTo, chatAs, snapshot"| WB

    GE -->|current_word_p1 / game_state| P1
    GE -->|current_word_p2 / game_state| P2
    GE -->|current_word_p1 / game_state| VR
```

### Rôle des agents et intégration Whiteboard

| Agent | Rôle | Communications clés |
|---|---|---|
| [`GameEngine`](src/game_engine/agent.py) | Machine à états (`IDLE`, `SOLO_BOSS`, `DUEL_1V1`, `VOCAL_TRAINING`, `GAME_OVER`), dégâts, combos, WPM/précision | Inputs `mode_command`, `p1/p2_word_attempt`, `vocal_word_recognized`, `chat_feedback` ; Services `start_game`, `stop_game`, `submit_word` |
| [`WordBank`](src/word_bank/agent.py) | Dictionnaire `easy`/`medium`/`hard` sans répétition immédiate | Service `request_word(player_id, difficulty)` → reply `word_assigned` ; Outputs `next_word`, `word_weight` |
| [`TypingClient`](src/typing_client/agent.py) | Capture clavier temps réel (GUI Tkinter avec coloration préfixe + fallback `--cli`) | Inputs `target_word`, `game_state` ; Outputs `typed_word` (`mot\|ms`), `keystroke_error` |
| [`WhiteboardRenderer`](src/whiteboard_renderer/agent.py) | Rendu incrémental par diff (`WhiteboardSceneDiff`) et cache des `elementId` sans clignotement | Observe `whiteboardWidth/Height`, `lastAction`, `ui_error` ; appelle `addShape`, `addText`, `setStringProperty`, `setDoubleProperty`, `moveTo`, `remove`, `hideLabels`, `chatAs`, `snapshot` |
| [`VoiceRecognizer`](src/voice_recognizer/agent.py) | *(Optionnel)* Capture micro (`SpeechRecognition`) ou simulation (`--mock`) | Inputs `target_word`, `game_state` ; Outputs `recognized_word`, `speech_confidence`, `speech_latency_ms` |
| `Whiteboard` | Agent fourni (`Whiteboard-win64/Whiteboard-win64/Whiteboard.exe`) | Inputs `title`, `backgroundColor`, `chatMessage`, `clear`, `labelsVisible` ; Outputs `whiteboard*`, `lastChatMessage`, `lastAction`, `ui_error` |

---

## 3. Structure du Projet

```text
TP-Ingescape/
├── README.md                          # Documentation principale
├── requirements.txt                   # Dépendances Python (ingescape, SpeechRecognition)
├── docs/
│   ├── architecture.md                # Architecture détaillée & diagrammes de séquence
│   ├── requirements.md                # Exigences traçables (REQ-FUNC-*, REQ-WB-*, REQ-SYS-*)
│   └── specifications.md              # Spécifications minimales IOP/attributs/services
├── system/
│   ├── LexiSiege.igsplatform          # Plateforme Ingescape (ouvrable via Open a Circle v3 platform)
│   ├── LexiSiege.igssystem            # Modèle système descriptif JSON
│   └── definitions/*.json             # Définitions JSON individuelles des 7 agents (dont Whiteboard)
├── src/
│   ├── common/                        # Configuration globale & helpers réseau Ingescape
│   ├── game_engine/                   # Logique pure (logic.py) + agent Ingescape (agent.py)
│   ├── word_bank/                     # Lexique anti-répétition (words.py) + agent (agent.py)
│   ├── typing_client/                 # Client clavier P1/P2 (GUI Tkinter + --cli)
│   ├── whiteboard_renderer/           # Diff de scène (scene.py) + adaptateur Whiteboard (agent.py)
│   └── voice_recognizer/              # Agent vocal optionnel (+ mode --mock)
├── scripts/
│   ├── launch_platform.ps1            # Lanceur Windows (Whiteboard + agents Python)
│   ├── launch_platform.sh             # Lanceur Linux/macOS
│   └── build_windows.ps1              # Recompile LexiSiege-win64/LexiSiege.exe (csc.exe)
├── LexiSiege-win64/                   # Exécutable Windows autonome prêt à l'emploi (~3.3 Mo)
│   └── LexiSiege.exe                  # Interface graphique + tous les agents Ingescape
├── windows/src/                       # Sources C# (.NET Framework 4 + IngescapeCSharp.dll)
└── tests/
    ├── traceability.md                # Matrice de traçabilité REQ <-> Tests
    ├── test_*.py                      # Tests unitaires hors-ligne (unittest)
    └── vv/*.igsscript                 # Scripts V&V exécutables avec igs.exe
```

---

## 4. Installation & Lancement

### Option A — Exécutable Windows autonome *(recommandé, zéro installation)*

1. Double-cliquez directement sur [`LexiSiege-win64/LexiSiege.exe`](LexiSiege-win64/LexiSiege.exe).
2. L'application sélectionne par défaut **`Loopback Pseudo-Interface 1`** sur le port **`5670`** (fiable à 100 % en local même sur Wi-Fi public / pare-feu), démarre les 6 agents Ingescape et lance [`Whiteboard.exe`](Whiteboard-win64/Whiteboard-win64/Whiteboard.exe) sur la même interface.
3. Dès l'ouverture, l'écran d'accueil et le message de bienvenue s'affichent dans **Whiteboard.exe**. Cliquez sur **Solo (Boss)**, **1vs1 (Châteaux)** ou **Vocal (Oral)** (ou tapez `!solo`, `!1v1`, `!vocal` dans le chat du Whiteboard).
4. Pour voir tout le système dans **Ingescape Circle v4** :
   - Cliquez sur le bouton **Circle v4** dans `LexiSiege.exe` (ou ouvrez `Ingescape Circle v4`).
   - **Option rapide (voir le schéma complet directement)** : dans Circle v4, cliquez sur **`File → Open a Circle v3 platform`** et ouvrez [`system/LexiSiege.igsplatform`](system/LexiSiege.igsplatform) (tous les 7 agents et leurs liaisons s'affichent sur la vue).
   - **Option temps réel (`CONNECT`)** : en haut à droite de Circle v4, passez le sélecteur réseau sur **`Loopback Pseudo-Interface 1 | 5670`** (au lieu de `Wi-Fi 2`) et **basculez le bouton `CONNECT` sur ON (orange)** ; ouvrez ensuite le bouton **`+`** (barre flottante à gauche) → **Running instances** pour glisser les agents actifs sur le canvas (puis `File → Save` pour sauvegarder votre `.igssystem` natif).
   - *Jeu en réseau (2 PC)* : sur les deux PC, basculez le sélecteur réseau sur `Wi-Fi` / `Ethernet` (réseau Windows en profil *Privé*) et choisissez **Client J2 (LAN)** sur le 2e PC.
   - *Recompilation depuis les sources C#* (via `csc.exe` intégré à Windows, aucun IDE requis) :
     ```powershell
     .\scripts\build_windows.ps1
     ```

### Rôle concret du Whiteboard et d'Ingescape Circle v4

- **Whiteboard (`Whiteboard.exe`)** = l'**écran de jeu principal** :
  - `WhiteboardRenderer` pilote ses services (`addShape`, `addText`, `setStringProperty`, `setDoubleProperty`, `moveTo`, `remove`, `setTitle`, `setBackgroundColor`, `hideLabels`, `chatAs`, `snapshot`) pour afficher le Boss, les Châteaux J1/J2, les barres de PV, le mot cible, le combo et le journal de combat.
  - `GameEngine` observe `Whiteboard.lastChatMessage` pour exécuter les commandes tapées directement dans le chat (`!solo`, `!1v1`, `!vocal`, `!stop`).
- **Ingescape Circle v4** = l'**outil de supervision, d'architecture et de test** :
  - À la connexion sur la même interface/port (`5670`), Circle v4 découvre automatiquement tous les agents actifs de `LexiSiege.exe` et `Whiteboard.exe`, affiche les flux de données en direct, permet d'importer les définitions [`system/definitions/*.json`](system/definitions/GameEngine.json) et de sauvegarder le `.igssystem` complet du système pour le rendu de TP.

### Option A bis — Application macOS (`LexiSiege.app`)

1. Double-cliquez directement sur [`LexiSiege.app`](LexiSiege.app) (ou lancez `open LexiSiege.app` dans le terminal).
2. L'application embarque les 6 agents Ingescape v4 (`GameEngine`, `WordBank`, `WhiteboardRenderer`, `Player1`, `Player2`, `VoiceRecognizer`), un **aperçu Arène intégré** (jouable immédiatement même sans `Whiteboard.app`), la saisie clavier/vocale et un bouton **Circle v4** pour ouvrir `Ingescape Circle v4`.
3. Si un agent `Whiteboard` Ingescape est actif sur le réseau, il est détecté et piloté automatiquement.
4. Pour regénérer le bundle `.app` :
   ```bash
   ./scripts/build_macos.sh
   ```

### Option B — Version Python multiplateforme

#### Prérequis
- **Python 3.10+**
- **Ingescape Circle v4** et **Whiteboard** (fourni dans [`Whiteboard-win64`](Whiteboard-win64/Whiteboard-win64/Whiteboard.exe))
- Installation des dépendances Python :
  ```bash
  pip install -r requirements.txt
  ```

#### Lancement rapide (Python)

**Windows (PowerShell) :**
```powershell
# Mode Solo Boss
.\scripts\launch_platform.ps1 -Mode solo

# Mode 1vs1 (2 fenêtres Player1 + Player2)
.\scripts\launch_platform.ps1 -Mode 1v1

# Mode Vocal (avec simulation clavier sans micro)
.\scripts\launch_platform.ps1 -Mode vocal -MockVoice
```

**Linux / macOS :**
```bash
./scripts/launch_platform.sh solo
```

**Lancement manuel agent par agent (ou sur plusieurs machines sur le même réseau) :**
```bash
python -m src.word_bank.agent --port 5670
python -m src.game_engine.agent --port 5670
python -m src.whiteboard_renderer.agent --port 5670
python -m src.typing_client.agent --name Player1 --player P1 --port 5670
# Pour le 1vs1 (sur le même PC ou un second poste) :
python -m src.typing_client.agent --name Player2 --player P2 --port 5670
```
*(Utilisez `--device "<interface>"` si plusieurs cartes réseau sont actives, ex. `--device Wi-Fi`.)*

### Commandes dans le chat du Whiteboard
- `!solo`, `!solo hard` : lance le Combat de Boss
- `!1v1`, `!1v1 medium` : lance la Bataille de Châteaux
- `!vocal` : lance l'Entraînement Oral
- `!stop` / `!help` : arrête la partie ou affiche l'aide

---

## 5. Ingénierie Système, Tests & V&V

- **Spécifications & Exigences** : voir [`docs/requirements.md`](docs/requirements.md) et [`docs/specifications.md`](docs/specifications.md).
- **Tests unitaires (hors-ligne, sans Whiteboard ni réseau requis)** :
  ```bash
  python -m unittest discover -s tests -v
  ```
- **Scripts V&V Ingescape (`.igsscript`)** avec plateforme active :
  ```bash
  igs --device "<interface>" --port 5670 --system system/LexiSiege.igssystem --script tests/vv/vv_solo_boss.igsscript
  ```
- **Traçabilité complète** : voir [`tests/traceability.md`](tests/traceability.md).
