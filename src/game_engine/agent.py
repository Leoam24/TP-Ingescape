"""Agent Ingescape GameEngine : coordonne la partie et dialogue avec les autres agents."""

from __future__ import annotations

import json
import threading
from typing import Set

from src.common.config import STATE_IDLE
from src.common.igs_helpers import (
    build_base_arg_parser,
    require_ingescape,
    run_event_loop,
    safe_mapping_add,
    start_agent,
)
from src.game_engine.logic import (
    GameEngineLogic,
    GameTurnResult,
    parse_chat_command,
    parse_vocal_payload,
    parse_word_payload,
)

try:
    import ingescape as igs
except ImportError:  # pragma: no cover
    igs = None  # type: ignore[assignment]


class GameEngineAgent:
    """Adaptateur Ingescape autour de GameEngineLogic."""

    def __init__(self) -> None:
        self.logic = GameEngineLogic()
        self._lock = threading.Lock()
        self._known_agents: Set[str] = set()

    def register(self, agent_name: str = "GameEngine") -> None:
        """Déclare l'interface Ingescape de GameEngine et observe les événements réseau."""
        require_ingescape()
        igs.agent_set_name(agent_name)
        igs.definition_set_package("lexisiege::core")
        igs.definition_set_class("GameEngine")
        igs.definition_set_version("1.0.0")
        igs.definition_set_description("Orchestrateur central LexiSiege")

        # Inputs
        igs.input_create("mode_command", igs.STRING_T, "")
        igs.input_create("p1_word_attempt", igs.STRING_T, "")
        igs.input_create("p2_word_attempt", igs.STRING_T, "")
        igs.input_create("vocal_word_recognized", igs.STRING_T, "")
        igs.input_create("chat_feedback", igs.STRING_T, "")

        # Outputs
        igs.output_create("game_state", igs.STRING_T, STATE_IDLE)
        igs.output_create("current_word_p1", igs.STRING_T, "")
        igs.output_create("current_word_p2", igs.STRING_T, "")
        igs.output_create("hud_snapshot_json", igs.STRING_T, json.dumps(self.logic.to_hud_snapshot()))
        igs.output_create("wb_title", igs.STRING_T, "LexiSiege Arena")
        igs.output_create("wb_bg_color", igs.STRING_T, self.logic.preferred_bg_color())
        igs.output_create("wb_chat_msg", igs.STRING_T, "")
        igs.output_create("wb_clear", igs.IMPULSION_T, None)
        igs.output_create("wb_labels_visible", igs.BOOL_T, False)

        # Attributes
        igs.attribute_create("difficulty", igs.STRING_T, "medium")
        igs.attribute_create("combo_threshold", igs.INTEGER_T, 5)
        igs.attribute_create("base_damage", igs.INTEGER_T, 15)

        # Observations
        igs.observe_input("mode_command", self._on_mode_command, None)
        igs.observe_input("p1_word_attempt", self._on_p1_attempt, None)
        igs.observe_input("p2_word_attempt", self._on_p2_attempt, None)
        igs.observe_input("vocal_word_recognized", self._on_vocal_recognized, None)
        igs.observe_input("chat_feedback", self._on_chat_feedback, None)
        igs.observe_attribute("base_damage", self._on_base_damage_attr, None)
        igs.observe_agent_events(self._on_agent_event, None)

        # Services
        igs.service_init("start_game", self._svc_start_game, None)
        igs.service_arg_add("start_game", "mode", igs.STRING_T)
        igs.service_arg_add("start_game", "difficulty", igs.STRING_T)

        igs.service_init("stop_game", self._svc_stop_game, None)

        igs.service_init("submit_word", self._svc_submit_word, None)
        igs.service_arg_add("submit_word", "player_id", igs.STRING_T)
        igs.service_arg_add("submit_word", "typed_word", igs.STRING_T)
        igs.service_arg_add("submit_word", "elapsed_ms", igs.INTEGER_T)

        # Reply service depuis WordBank
        igs.service_init("word_assigned", self._svc_word_assigned, None)
        igs.service_arg_add("word_assigned", "player_id", igs.STRING_T)
        igs.service_arg_add("word_assigned", "word", igs.STRING_T)
        igs.service_arg_add("word_assigned", "weight", igs.INTEGER_T)

        # Mappings entrants automatiques
        safe_mapping_add("chat_feedback", "Whiteboard", "lastChatMessage")
        safe_mapping_add("p1_word_attempt", "Player1", "typed_word")
        safe_mapping_add("p2_word_attempt", "Player2", "typed_word")
        safe_mapping_add("vocal_word_recognized", "VoiceRecognizer", "recognized_word")

    def _publish_state(self, result: GameTurnResult, reset_board: bool = False) -> None:
        snap = self.logic.to_hud_snapshot()
        igs.output_set_string("game_state", self.logic.state)
        igs.output_set_string("current_word_p1", self.logic.players["P1"].target_word)
        igs.output_set_string("current_word_p2", self.logic.players["P2"].target_word)
        igs.output_set_string("hud_snapshot_json", json.dumps(snap, ensure_ascii=False))
        igs.output_set_string("wb_bg_color", self.logic.preferred_bg_color())
        igs.output_set_string("wb_title", f"LexiSiege — {self.logic.state}")
        igs.output_set_bool("wb_labels_visible", False)

        if reset_board:
            igs.output_set_impulsion("wb_clear")

        if result.chat_announcement:
            igs.output_set_string("wb_chat_msg", result.chat_announcement)

        if result.request_next_for and "WordBank" in self._known_agents:
            for pid in result.request_next_for:
                igs.service_call("WordBank", "request_word", (pid, self.logic.difficulty), pid)

        if result.victory and "WhiteboardRenderer" in self._known_agents:
            igs.service_call("WhiteboardRenderer", "capture_victory_snapshot", (), "")

    def _start_mode(self, mode: str, difficulty: str) -> None:
        with self._lock:
            result = self.logic.start_game(mode, difficulty)
        if result.accepted:
            self._publish_state(result, reset_board=True)
        elif result.chat_announcement:
            igs.output_set_string("wb_chat_msg", result.chat_announcement)

    def _on_agent_event(
        self, event: int, _uuid: str, name: str, _data: object, _my_data: object
    ) -> None:
        if event == igs.AGENT_KNOWS_US:
            self._known_agents.add(name)
            if name == "Whiteboard":
                igs.output_set_string("wb_title", "LexiSiege Arena")
                igs.output_set_string("wb_bg_color", self.logic.preferred_bg_color())
                igs.output_set_bool("wb_labels_visible", False)
                igs.output_set_string(
                    "wb_chat_msg",
                    "Bienvenue dans LexiSiege ! Commandes : !solo | !1v1 | !vocal | !stop",
                )
        elif event == igs.AGENT_EXITED:
            self._known_agents.discard(name)

    def _on_base_damage_attr(
        self, _iop_type: int, _name: str, _vtype: int, value: object, _data: object
    ) -> None:
        if isinstance(value, int) and value > 0:
            with self._lock:
                self.logic.base_damage = value

    def _on_mode_command(
        self, _iop_type: int, _name: str, _vtype: int, value: object, _data: object
    ) -> None:
        if not isinstance(value, str) or not value.strip():
            return
        cmd = value.strip().lower()
        if cmd in ("stop", "reset"):
            with self._lock:
                res = self.logic.stop_game()
            self._publish_state(res, reset_board=True)
            return
        parts = cmd.split()
        diff = parts[1] if len(parts) > 1 else "medium"
        self._start_mode(parts[0], diff)

    def _on_chat_feedback(
        self, _iop_type: int, _name: str, _vtype: int, value: object, _data: object
    ) -> None:
        if not isinstance(value, str):
            return
        parsed = parse_chat_command(value)
        if not parsed:
            return
        cmd, diff = parsed
        if cmd == "help":
            igs.output_set_string(
                "wb_chat_msg", "Commandes : !solo [easy|medium|hard], !1v1, !vocal, !stop"
            )
        elif cmd in ("stop", "reset"):
            with self._lock:
                res = self.logic.stop_game()
            self._publish_state(res, reset_board=True)
        else:
            self._start_mode(cmd, diff)

    def _handle_typing(self, player_id: str, raw: object) -> None:
        if not isinstance(raw, str) or not raw.strip():
            return
        word, elapsed = parse_word_payload(raw)
        with self._lock:
            res = self.logic.submit_typing(player_id, word, elapsed)
        if res.accepted:
            self._publish_state(res)

    def _on_p1_attempt(
        self, _iop_type: int, _name: str, _vtype: int, value: object, _data: object
    ) -> None:
        self._handle_typing("P1", value)

    def _on_p2_attempt(
        self, _iop_type: int, _name: str, _vtype: int, value: object, _data: object
    ) -> None:
        self._handle_typing("P2", value)

    def _on_vocal_recognized(
        self, _iop_type: int, _name: str, _vtype: int, value: object, _data: object
    ) -> None:
        if not isinstance(value, str) or not value.strip():
            return
        word, conf, latency = parse_vocal_payload(value)
        with self._lock:
            res = self.logic.submit_vocal(word, conf, latency)
        if res.accepted:
            self._publish_state(res)

    def _svc_start_game(
        self, _sender: str, _uuid: str, _svc: str, arguments: tuple, _token: str, _data: object
    ) -> None:
        mode = str(arguments[0]) if len(arguments) > 0 and arguments[0] else "solo"
        diff = str(arguments[1]) if len(arguments) > 1 and arguments[1] else "medium"
        self._start_mode(mode, diff)

    def _svc_stop_game(
        self, _sender: str, _uuid: str, _svc: str, _args: tuple, _token: str, _data: object
    ) -> None:
        with self._lock:
            res = self.logic.stop_game()
        self._publish_state(res, reset_board=True)

    def _svc_submit_word(
        self, _sender: str, _uuid: str, _svc: str, arguments: tuple, _token: str, _data: object
    ) -> None:
        if len(arguments) < 2:
            return
        pid = str(arguments[0])
        word = str(arguments[1])
        elapsed = int(arguments[2]) if len(arguments) > 2 else 1200
        with self._lock:
            res = self.logic.submit_typing(pid, word, elapsed)
        if res.accepted:
            self._publish_state(res)

    def _svc_word_assigned(
        self, _sender: str, _uuid: str, _svc: str, arguments: tuple, _token: str, _data: object
    ) -> None:
        if len(arguments) < 3:
            return
        pid, word, weight = str(arguments[0]), str(arguments[1]), int(arguments[2])
        with self._lock:
            self.logic.assign_word(pid, word, weight)
            snap = self.logic.to_hud_snapshot()
        if pid == "P1":
            igs.output_set_string("current_word_p1", word)
        elif pid == "P2":
            igs.output_set_string("current_word_p2", word)
        igs.output_set_string("hud_snapshot_json", json.dumps(snap, ensure_ascii=False))


def main() -> None:
    parser = build_base_arg_parser("Agent GameEngine pour LexiSiege", "GameEngine")
    args = parser.parse_args()
    agent = GameEngineAgent()
    agent.register(args.name)
    stop_event = start_agent(
        args.name, device=args.device, port=args.port, ip_address=args.ip, verbose=args.verbose
    )
    run_event_loop(stop_event)


if __name__ == "__main__":
    main()
