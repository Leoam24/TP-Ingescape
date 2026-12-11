# Matrice de Traçabilité V&V — LexiSiege

Ce document assure la traçabilité bidirectionnelle entre les exigences ([docs/requirements.md](../docs/requirements.md)) et les scripts de Vérification & Validation.

| Exigence | Test Unitaire (`tests/`) | Script Ingescape (`tests/vv/`) | Critère vérifié |
|---|---|---|---|
| `REQ-FUNC-01` | `test_game_logic.py::test_solo_combo_and_boss_victory`, `test_duel_1v1_shield_and_castle_destruction`, `test_vocal_mode_confidence_and_completion` | `vv_solo_boss.igsscript`, `vv_duel_1v1.igsscript`, `vv_whiteboard_ui.igsscript` | Transitions vers `SOLO_BOSS`, `DUEL_1V1`, `VOCAL_TRAINING`, `IDLE`. |
| `REQ-FUNC-02` | `test_game_logic.py::test_solo_combo_and_boss_victory` | `vv_solo_boss.igsscript` | Réduction PV du boss et victoire à `0 PV`. |
| `REQ-FUNC-03` | `test_game_logic.py::test_combo_tiers`, `test_solo_error_breaks_combo_and_boss_counterattacks` | `vv_solo_boss.igsscript` | Multiplicateurs `x1/x2/x3/x4`, reset sur erreur, contre-attaque boss. |
| `REQ-FUNC-04` | `test_game_logic.py::test_duel_1v1_shield_and_castle_destruction` | `vv_duel_1v1.igsscript` | Dégâts inter-châteaux, bouclier toutes les 3 réussites, victoire. |
| `REQ-FUNC-05` | `test_game_logic.py::test_vocal_mode_confidence_and_completion` | `vv_whiteboard_ui.igsscript` | Seuil de confiance `>= 0.50`, tolérance casse/accents, objectif oral. |
| `REQ-FUNC-06` | `test_word_bank.py::*` | `vv_duel_1v1.igsscript` | Non-répétition immédiate, pondération par difficulté, WPM/précision. |
| `REQ-WB-01` | — *(couvert par intégration)* | `vv_whiteboard_ui.igsscript` | Mappings vers `title`, `backgroundColor`, `chatMessage`, `clear`, `labelsVisible`. |
| `REQ-WB-02` | `test_whiteboard_scene.py::test_resize_emits_move_and_width_updates` | `vv_whiteboard_ui.igsscript` | Adaptation à `whiteboardWidth`/`Height` et commandes via `lastChatMessage`. |
| `REQ-WB-03` | `test_whiteboard_scene.py::test_incremental_diff_avoids_recreating_elements` | `vv_whiteboard_ui.igsscript` | Diff incrémental sans `clear` à chaque mot (`setStringProperty`, `setDoubleProperty`). |
| `REQ-WB-04` | `test_whiteboard_scene.py::test_vocal_layout_renders_progress_bar` | `vv_whiteboard_ui.igsscript` | Annonces `chatAs`, `setTitle`, `snapshot` sur victoire. |
| `REQ-SYS-01` | Ensemble des suites `tests/test_*.py` | `vv_solo_boss.igsscript`, `vv_duel_1v1.igsscript` | Découplage multi-agents ZeroMQ (`GameEngine`, `WordBank`, `TypingClient`, `WhiteboardRenderer`). |
| `REQ-SYS-02` | `test_game_logic.py` | `vv_solo_boss.igsscript`, `vv_duel_1v1.igsscript` | Exécution nominale sans l'agent optionnel `VoiceRecognizer`. |
| `REQ-SYS-03` | `test_game_logic.py::test_chat_command_and_malformed_inputs_resilience` | `vv_solo_boss.igsscript`, `vv_whiteboard_ui.igsscript` | Tolérance aux entrées vides, JSON invalide, commandes inconnues. |
| `REQ-SYS-04` | `python -m unittest discover -s tests -v` | `igs.exe --script ...` | Couverture complète et reproductible. |

## Exécution des tests

```bash
# 1. Tests unitaires hors-ligne (sans réseau ni Whiteboard requis)
python -m unittest discover -s tests -v

# 2. Tests d'intégration V&V (avec Whiteboard + agents lancés)
igs --device "<votre_interface>" --port 5670 --system system/LexiSiege.igssystem --script tests/vv/vv_solo_boss.igsscript
```
