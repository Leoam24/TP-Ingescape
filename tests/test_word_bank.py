"""Tests unitaires de WordBank (REQ-FUNC-06)."""

import unittest

from src.word_bank.words import WORD_POOLS, WordSelector, compute_word_weight, normalize_word


class TestWordBank(unittest.TestCase):
    def test_no_immediate_repeat_per_player(self) -> None:
        selector = WordSelector(seed=42)
        prev = None
        for _ in range(30):
            word, weight = selector.pick_word("medium", player_id="P1")
            self.assertIn(word, WORD_POOLS["medium"])
            self.assertGreater(weight, 0)
            self.assertNotEqual(word, prev)
            prev = word

    def test_unknown_difficulty_falls_back_to_medium(self) -> None:
        selector = WordSelector(seed=7)
        word, _ = selector.pick_word("impossible", player_id="P2")
        self.assertIn(word, WORD_POOLS["medium"])

    def test_word_weight_scales_with_difficulty(self) -> None:
        self.assertGreater(
            compute_word_weight("architecture", "hard"),
            compute_word_weight("roi", "easy"),
        )

    def test_normalize_word_strips_accents_and_case(self) -> None:
        self.assertEqual(normalize_word("  Château "), "chateau")
        self.assertEqual(normalize_word("Éloquence"), "eloquence")


if __name__ == "__main__":
    unittest.main()
