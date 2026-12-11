"""Tests unitaires du cœur métier GameEngine (REQ-FUNC-01..06, REQ-SYS-03)."""

import unittest

from src.common.config import (
    BOSS_COUNTER_DAMAGE,
    DEFAULT_BOSS_MAX_HP,
    DEFAULT_CASTLE_MAX_HP,
    DEFAULT_PLAYER_MAX_HP,
    STATE_DUEL_1V1,
    STATE_GAME_OVER,
    STATE_IDLE,
    STATE_SOLO_BOSS,
    STATE_VOCAL_TRAINING,
)
from src.game_engine.logic import (
    GameEngineLogic,
    compute_combo_multiplier,
    parse_chat_command,
    parse_vocal_payload,
    parse_word_payload,
)
from src.word_bank.words import WordSelector


class TestGameLogic(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = GameEngineLogic(fallback_selector=WordSelector(seed=123))

    def test_combo_tiers(self) -> None:
        self.assertEqual(compute_combo_multiplier(0), 1)
        self.assertEqual(compute_combo_multiplier(2), 1)
        self.assertEqual(compute_combo_multiplier(3), 2)
        self.assertEqual(compute_combo_multiplier(5), 3)
        self.assertEqual(compute_combo_multiplier(10), 4)

    def test_solo_combo_and_boss_victory(self) -> None:
        res = self.engine.start_game("solo", "easy")
        self.assertTrue(res.accepted)
        self.assertEqual(self.engine.state, STATE_SOLO_BOSS)
        self.assertEqual(self.engine.boss_hp, DEFAULT_BOSS_MAX_HP)

        # 5 mots corrects d'affilée -> combo x3 atteint
        for i in range(5):
            target = self.engine.players["P1"].target_word
            turn = self.engine.submit_typing("P1", target, elapsed_ms=1000)
            self.assertTrue(turn.accepted)
            self.assertEqual(self.engine.players["P1"].streak, i + 1)

        self.assertEqual(compute_combo_multiplier(self.engine.players["P1"].streak), 3)
        self.assertLess(self.engine.boss_hp, DEFAULT_BOSS_MAX_HP)

        # Poursuite jusqu'à victoire
        while self.engine.state == STATE_SOLO_BOSS:
            target = self.engine.players["P1"].target_word
            self.engine.submit_typing("P1", target, elapsed_ms=900)

        self.assertEqual(self.engine.state, STATE_GAME_OVER)
        self.assertEqual(self.engine.winner, "P1")
        self.assertEqual(self.engine.boss_hp, 0)

    def test_solo_error_breaks_combo_and_boss_counterattacks(self) -> None:
        self.engine.start_game("solo", "easy")
        target = self.engine.players["P1"].target_word
        self.engine.submit_typing("P1", target, 1000)
        self.assertEqual(self.engine.players["P1"].streak, 1)

        turn = self.engine.submit_typing("P1", "faute_volontaire", 1000)
        self.assertTrue(turn.accepted)
        self.assertEqual(self.engine.players["P1"].streak, 0)
        self.assertEqual(self.engine.players["P1"].errors, 1)
        self.assertEqual(self.engine.players["P1"].hp, DEFAULT_PLAYER_MAX_HP - BOSS_COUNTER_DAMAGE)

    def test_duel_1v1_shield_and_castle_destruction(self) -> None:
        self.engine.start_game("1v1", "medium")
        self.assertEqual(self.engine.state, STATE_DUEL_1V1)
        self.assertEqual(self.engine.players["P1"].hp, DEFAULT_CASTLE_MAX_HP)
        self.assertEqual(self.engine.players["P2"].hp, DEFAULT_CASTLE_MAX_HP)

        # 3 mots de P1 -> dégâts sur P2 + gain de bouclier pour P1
        for _ in range(3):
            w1 = self.engine.players["P1"].target_word
            self.engine.submit_typing("P1", w1, 900)

        self.assertGreater(self.engine.players["P1"].shield, 0)
        self.assertLess(self.engine.players["P2"].hp, DEFAULT_CASTLE_MAX_HP)

        # P1 finit le château de P2
        while self.engine.state == STATE_DUEL_1V1:
            w1 = self.engine.players["P1"].target_word
            self.engine.submit_typing("P1", w1, 800)

        self.assertEqual(self.engine.state, STATE_GAME_OVER)
        self.assertEqual(self.engine.winner, "P1")
        self.assertEqual(self.engine.players["P2"].hp, 0)

    def test_vocal_mode_confidence_and_completion(self) -> None:
        self.engine.vocal_goal = 3
        self.engine.start_game("vocal", "easy")
        self.assertEqual(self.engine.state, STATE_VOCAL_TRAINING)

        # Confiance insuffisante rejetée
        low_conf = self.engine.submit_vocal(self.engine.players["P1"].target_word, confidence=0.30)
        self.assertTrue(low_conf.accepted)
        self.assertEqual(self.engine.players["P1"].words_ok, 0)
        self.assertEqual(self.engine.players["P1"].errors, 1)

        # 3 prononciations valides (tolérance casse/accents)
        for _ in range(3):
            w = self.engine.players["P1"].target_word.upper()
            self.engine.submit_vocal(w, confidence=0.92, latency_ms=900)

        self.assertEqual(self.engine.state, STATE_GAME_OVER)
        self.assertEqual(self.engine.winner, "P1")
        self.assertEqual(self.engine.players["P1"].words_ok, 3)

    def test_chat_command_and_malformed_inputs_resilience(self) -> None:
        self.assertEqual(parse_chat_command("Joueur: !solo hard"), ("solo", "hard"))
        self.assertEqual(parse_chat_command("!1vs1"), ("1v1", "medium"))
        self.assertIsNone(parse_chat_command("Bonjour tout le monde"))

        self.assertEqual(parse_word_payload("dragon|850"), ("dragon", 850))
        self.assertEqual(parse_word_payload("dragon|bad"), ("dragon", 1500))
        self.assertEqual(parse_vocal_payload("dragon|0.88|700"), ("dragon", 0.88, 700))

        # Mode inconnu et soumission à vide sans crash
        bad_mode = self.engine.start_game("battle_royale")
        self.assertFalse(bad_mode.accepted)
        self.assertEqual(self.engine.state, STATE_IDLE)
        self.assertFalse(self.engine.submit_typing("P1", "").accepted)


if __name__ == "__main__":
    unittest.main()
