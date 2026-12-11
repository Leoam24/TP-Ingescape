"""Tests unitaires du moteur de scène WhiteboardRenderer (REQ-WB-02, REQ-WB-03)."""

import unittest

from src.game_engine.logic import GameEngineLogic
from src.whiteboard_renderer.scene import WhiteboardSceneDiff, build_scene_layout
from src.word_bank.words import WordSelector


class TestWhiteboardScene(unittest.TestCase):
    def test_incremental_diff_avoids_recreating_elements(self) -> None:
        engine = GameEngineLogic(fallback_selector=WordSelector(seed=5))
        engine.start_game("solo", "medium")
        diff = WhiteboardSceneDiff()

        # Frame 1 : création initiale
        cmds_initial = diff.diff(build_scene_layout(engine.to_hud_snapshot(), 800, 600))
        self.assertTrue(any(c.op == "addShape" for c in cmds_initial))
        self.assertTrue(any(c.op == "addText" for c in cmds_initial))

        # Frame 2 après un mot validé : uniquement des updates incrémentaux
        target = engine.players["P1"].target_word
        engine.submit_typing("P1", target, 1000)
        cmds_update = diff.diff(build_scene_layout(engine.to_hud_snapshot(), 800, 600))

        self.assertFalse(any(c.op in ("addShape", "addText", "remove") for c in cmds_update))
        self.assertTrue(any(c.op == "setDoubleProperty" and c.key == "boss_hp_fill" for c in cmds_update))
        self.assertTrue(any(c.op == "setStringProperty" and c.key == "word_text" for c in cmds_update))

    def test_resize_emits_move_and_width_updates(self) -> None:
        engine = GameEngineLogic(fallback_selector=WordSelector(seed=9))
        engine.start_game("1v1", "easy")
        diff = WhiteboardSceneDiff()
        diff.diff(build_scene_layout(engine.to_hud_snapshot(), 800, 600))

        cmds_resize = diff.diff(build_scene_layout(engine.to_hud_snapshot(), 1024, 720))
        self.assertTrue(any(c.op == "moveTo" and c.key == "p2_castle" for c in cmds_resize))
        self.assertTrue(any(c.op == "setDoubleProperty" and c.key == "banner_bg" for c in cmds_resize))

    def test_vocal_layout_renders_progress_bar(self) -> None:
        engine = GameEngineLogic(fallback_selector=WordSelector(seed=1))
        engine.start_game("vocal", "easy")
        elements = build_scene_layout(engine.to_hud_snapshot(), 800, 600)
        keys = {e.key for e in elements}
        self.assertIn("vocal_fill", keys)
        self.assertIn("word_text", keys)


if __name__ == "__main__":
    unittest.main()
