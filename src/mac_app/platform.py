"""Plateforme multi-agents Ingescape v4 dans un seul processus pour l'app macOS."""

from __future__ import annotations

import json
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Set

from src.common.config import DEFAULT_PORT, STATE_IDLE
from src.game_engine.logic import (
    GameEngineLogic,
    GameTurnResult,
    parse_chat_command,
    parse_vocal_payload,
    parse_word_payload,
)
from src.whiteboard_renderer.scene import RenderCommand, WhiteboardSceneDiff, build_scene_layout
from src.word_bank.words import WordSelector

try:
    import ingescape as igs
except ImportError:  # pragma: no cover
    igs = None  # type: ignore[assignment]


class MacIngescapePlatform:
    """Heberge les 6 agents LexiSiege (ou uniquement Player2 en mode Client J2 LAN)."""

    def __init__(
        self,
        on_snapshot: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_whiteboard_status: Optional[Callable[[bool], None]] = None,
        on_log: Optional[Callable[[str], None]] = None,
        on_remote_p2_target: Optional[Callable[[str], None]] = None,
        on_remote_p2_state: Optional[Callable[[str], None]] = None,
    ) -> None:
        self._on_snapshot = on_snapshot
        self._on_wb_status = on_whiteboard_status
        self._on_log = on_log
        self._on_remote_p2_target = on_remote_p2_target
        self._on_remote_p2_state = on_remote_p2_state

        self._logic_lock = threading.Lock()
        self._render_lock = threading.Lock()

        self.logic = GameEngineLogic()
        self.selector = WordSelector()
        self._diff = WhiteboardSceneDiff()

        self._element_ids: Dict[str, int] = {}
        self._pending: Dict[str, List[RenderCommand]] = {}
        self._known_agents: Set[str] = set()
        self._last_snapshot: Dict[str, Any] = self.logic.to_hud_snapshot()

        self._wb_width = 800
        self._wb_height = 600
        self._wb_online = False
        self._started = False
        self._role = "host"

        self._p1_word_start = time.monotonic()
        self._p2_word_start = time.monotonic()
        self._voice_word_start = time.monotonic()

        self._extra_agents: List[Any] = []
        self._word_bank_agent: Any = None
        self._renderer_agent: Any = None
        self._p1_agent: Any = None
        self._p2_agent: Any = None
        self._voice_agent: Any = None

    @property
    def is_started(self) -> bool:
        return self._started

    @property
    def is_whiteboard_online(self) -> bool:
        return self._wb_online

    @property
    def role(self) -> str:
        return self._role

    @staticmethod
    def list_devices() -> List[str]:
        if igs is None:
            return []
        try:
            return list(igs.net_devices_list() or [])
        except Exception:
            return []

    def current_snapshot(self) -> Dict[str, Any]:
        with self._logic_lock:
            return self.logic.to_hud_snapshot()

    def _emit_log(self, msg: str) -> None:
        if self._on_log is not None:
            self._on_log(msg)

    def _emit_snapshot(self, snap: Dict[str, Any]) -> None:
        if self._on_snapshot is not None:
            self._on_snapshot(snap)

    def _emit_wb_status(self, online: bool) -> None:
        self._wb_online = online
        if self._on_wb_status is not None:
            self._on_wb_status(online)

    def start(self, role: str = "host", device: Optional[str] = None, port: int = DEFAULT_PORT) -> None:
        if igs is None:
            raise RuntimeError(
                "Le module Python 'ingescape' est introuvable. Installez-le via: pip install ingescape"
            )
        if self._started:
            self.stop()

        self._role = role
        self._known_agents.clear()
        self._emit_wb_status(False)

        igs.log_set_console(False)
        igs.log_set_console_level(igs.LOG_WARN)

        if role == "host":
            self._setup_host_agents()
        else:
            self._setup_remote_p2_agent()

        chosen = (device or "").strip()
        if not chosen:
            devices = self.list_devices()
            chosen = devices[0] if devices else "127.0.0.1"

        if chosen == "127.0.0.1":
            res = igs.start_with_ip("127.0.0.1", int(port))
            self._emit_log(f"Ingescape démarré sur 127.0.0.1:{port} (code={res})")
        else:
            res = igs.start_with_device(chosen, int(port))
            self._emit_log(f"Ingescape démarré sur '{chosen}':{port} (code={res})")

        if res != igs.SUCCESS:
            self._cleanup_agents()
            raise RuntimeError(
                f"Impossible de démarrer Ingescape sur '{chosen}':{port} (code={res}). "
                "Vérifiez l'interface réseau sélectionnée."
            )

        self._started = True
        if role == "host":
            self._emit_snapshot(self.current_snapshot())

    def stop(self) -> None:
        if not self._started:
            return
        self._started = False
        self._deactivate_extra_agents()
        try:
            if igs is not None and igs.is_started():
                igs.stop()
        except Exception:
            pass
        self._cleanup_agents()
        self._emit_wb_status(False)
        self._emit_log("Plateforme Ingescape arrêtée.")

    def _deactivate_extra_agents(self) -> None:
        for ag in self._extra_agents:
            try:
                if ag.is_activated():
                    ag.deactivate()
            except Exception:
                pass

    def _cleanup_agents(self) -> None:
        self._extra_agents.clear()
        self._word_bank_agent = None
        self._renderer_agent = None
        self._p1_agent = None
        self._p2_agent = None
        self._voice_agent = None
        if igs is not None:
            try:
                igs.clear_mappings()
                igs.clear_definition()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Configuration des agents (Hôte complet)
    # ------------------------------------------------------------------
    def _setup_host_agents(self) -> None:
        # 1. Agent principal : GameEngine
        igs.agent_set_name("GameEngine")
        igs.definition_set_package("lexisiege::core")
        igs.definition_set_class("GameEngine")
        igs.definition_set_version("1.0.0")
        igs.definition_set_description("Orchestrateur central LexiSiege")

        igs.input_create("mode_command", igs.STRING_T, "")
        igs.input_create("p1_word_attempt", igs.STRING_T, "")
        igs.input_create("p2_word_attempt", igs.STRING_T, "")
        igs.input_create("vocal_word_recognized", igs.STRING_T, "")
        igs.input_create("chat_feedback", igs.STRING_T, "")

        igs.output_create("game_state", igs.STRING_T, STATE_IDLE)
        igs.output_create("current_word_p1", igs.STRING_T, "")
        igs.output_create("current_word_p2", igs.STRING_T, "")
        igs.output_create("hud_snapshot_json", igs.STRING_T, json.dumps(self.logic.to_hud_snapshot()))
        igs.output_create("wb_title", igs.STRING_T, "LexiSiege Arena")
        igs.output_create("wb_bg_color", igs.STRING_T, self.logic.preferred_bg_color())
        igs.output_create("wb_chat_msg", igs.STRING_T, "")
        igs.output_create("wb_clear", igs.IMPULSION_T, None)
        igs.output_create("wb_labels_visible", igs.BOOL_T, False)

        igs.attribute_create("difficulty", igs.STRING_T, "medium")
        igs.attribute_create("combo_threshold", igs.INTEGER_T, 5)
        igs.attribute_create("base_damage", igs.INTEGER_T, 15)

        igs.observe_input("mode_command", self._ge_on_mode_command, None)
        igs.observe_input("p1_word_attempt", self._ge_on_p1_attempt, None)
        igs.observe_input("p2_word_attempt", self._ge_on_p2_attempt, None)
        igs.observe_input("vocal_word_recognized", self._ge_on_vocal_recognized, None)
        igs.observe_input("chat_feedback", self._ge_on_chat_feedback, None)
        igs.observe_attribute("base_damage", self._ge_on_base_damage, None)
        igs.observe_agent_events(self._ge_on_agent_event, None)

        igs.service_init("start_game", self._ge_svc_start_game, None)
        igs.service_arg_add("start_game", "mode", igs.STRING_T)
        igs.service_arg_add("start_game", "difficulty", igs.STRING_T)

        igs.service_init("stop_game", self._ge_svc_stop_game, None)

        igs.service_init("submit_word", self._ge_svc_submit_word, None)
        igs.service_arg_add("submit_word", "player_id", igs.STRING_T)
        igs.service_arg_add("submit_word", "typed_word", igs.STRING_T)
        igs.service_arg_add("submit_word", "elapsed_ms", igs.INTEGER_T)

        igs.service_init("word_assigned", self._ge_svc_word_assigned, None)
        igs.service_arg_add("word_assigned", "player_id", igs.STRING_T)
        igs.service_arg_add("word_assigned", "word", igs.STRING_T)
        igs.service_arg_add("word_assigned", "weight", igs.INTEGER_T)

        igs.mapping_add("chat_feedback", "Whiteboard", "lastChatMessage")
        igs.mapping_add("p1_word_attempt", "Player1", "typed_word")
        igs.mapping_add("p2_word_attempt", "Player2", "typed_word")
        igs.mapping_add("vocal_word_recognized", "VoiceRecognizer", "recognized_word")

        # 2. Agent WordBank
        wb = igs.Agent("WordBank", False)
        wb.definition_set_package("lexisiege::data")
        wb.definition_set_class("WordBank")
        wb.definition_set_version("1.0.0")
        wb.definition_set_description("Dictionnaire et generateur de mots adaptatifs")
        wb.input_create("difficulty", igs.STRING_T, "medium")
        wb.input_create("next_word_trigger", igs.IMPULSION_T, None)
        wb.output_create("next_word", igs.STRING_T, "")
        wb.output_create("word_weight", igs.INTEGER_T, 1)
        wb.attribute_create("language", igs.STRING_T, "fr")
        wb.service_init("request_word", self._wb_on_request_word, None)
        wb.service_arg_add("request_word", "player_id", igs.STRING_T)
        wb.service_arg_add("request_word", "difficulty", igs.STRING_T)
        wb.service_reply_add("request_word", "word_assigned")
        wb.service_reply_arg_add("request_word", "word_assigned", "player_id", igs.STRING_T)
        wb.service_reply_arg_add("request_word", "word_assigned", "word", igs.STRING_T)
        wb.service_reply_arg_add("request_word", "word_assigned", "weight", igs.INTEGER_T)
        wb.activate()
        self._word_bank_agent = wb
        self._extra_agents.append(wb)

        # 3. Agent WhiteboardRenderer
        wr = igs.Agent("WhiteboardRenderer", False)
        wr.definition_set_package("lexisiege::ui")
        wr.definition_set_class("WhiteboardRenderer")
        wr.definition_set_version("1.0.0")
        wr.definition_set_description("Moteur de rendu graphique incremental sur Whiteboard")
        wr.input_create("hud_snapshot_json", igs.STRING_T, "{}")
        wr.input_create("wb_width", igs.INTEGER_T, 800)
        wr.input_create("wb_height", igs.INTEGER_T, 600)
        wr.input_create("wb_last_action", igs.STRING_T, "")
        wr.input_create("wb_ui_error", igs.STRING_T, "")
        wr.output_create("render_status", igs.STRING_T, "READY")

        wr.observe_input("hud_snapshot_json", self._wr_on_snapshot, None)
        wr.observe_input("wb_width", self._wr_on_wb_width, None)
        wr.observe_input("wb_height", self._wr_on_wb_height, None)
        wr.observe_input("wb_ui_error", self._wr_on_wb_error, None)
        wr.observe_agent_event(self._wr_on_agent_event, None)

        wr.service_init("force_redraw", self._wr_svc_force_redraw, None)
        wr.service_init("capture_victory_snapshot", self._wr_svc_capture_snapshot, None)
        wr.service_init("elementCreated", self._wr_svc_element_created, None)
        wr.service_arg_add("elementCreated", "elementId", igs.INTEGER_T)
        wr.service_init("getWhiteboardSizeResult", self._wr_svc_wb_size_result, None)
        wr.service_arg_add("getWhiteboardSizeResult", "width", igs.INTEGER_T)
        wr.service_arg_add("getWhiteboardSizeResult", "height", igs.INTEGER_T)
        wr.service_init("snapshotResult", self._wr_svc_noop, None)
        wr.service_arg_add("snapshotResult", "base64Png", igs.DATA_T)
        wr.service_init("actionResult", self._wr_svc_noop, None)
        wr.service_arg_add("actionResult", "succeeded", igs.BOOL_T)

        wr.mapping_add("hud_snapshot_json", "GameEngine", "hud_snapshot_json")
        wr.mapping_add("wb_width", "Whiteboard", "whiteboardWidth")
        wr.mapping_add("wb_height", "Whiteboard", "whiteboardHeight")
        wr.mapping_add("wb_last_action", "Whiteboard", "lastAction")
        wr.mapping_add("wb_ui_error", "Whiteboard", "ui_error")
        wr.activate()
        self._renderer_agent = wr
        self._extra_agents.append(wr)

        # 4. Agent Player1
        p1 = igs.Agent("Player1", False)
        p1.definition_set_package("lexisiege::input")
        p1.definition_set_class("TypingClient")
        p1.definition_set_version("1.0.0")
        p1.input_create("target_word", igs.STRING_T, "")
        p1.input_create("game_state", igs.STRING_T, STATE_IDLE)
        p1.output_create("typed_word", igs.STRING_T, "")
        p1.output_create("keystroke_error", igs.IMPULSION_T, None)
        p1.attribute_create("player_id", igs.STRING_T, "P1")
        p1.attribute_create("player_name", igs.STRING_T, "Joueur 1")
        p1.mapping_add("target_word", "GameEngine", "current_word_p1")
        p1.mapping_add("game_state", "GameEngine", "game_state")
        p1.activate()
        self._p1_agent = p1
        self._extra_agents.append(p1)

        # 5. Agent Player2
        p2 = igs.Agent("Player2", False)
        p2.definition_set_package("lexisiege::input")
        p2.definition_set_class("TypingClient")
        p2.definition_set_version("1.0.0")
        p2.input_create("target_word", igs.STRING_T, "")
        p2.input_create("game_state", igs.STRING_T, STATE_IDLE)
        p2.output_create("typed_word", igs.STRING_T, "")
        p2.output_create("keystroke_error", igs.IMPULSION_T, None)
        p2.attribute_create("player_id", igs.STRING_T, "P2")
        p2.attribute_create("player_name", igs.STRING_T, "Joueur 2")
        p2.mapping_add("target_word", "GameEngine", "current_word_p2")
        p2.mapping_add("game_state", "GameEngine", "game_state")
        p2.activate()
        self._p2_agent = p2
        self._extra_agents.append(p2)

        # 6. Agent VoiceRecognizer
        vr = igs.Agent("VoiceRecognizer", False)
        vr.definition_set_package("lexisiege::audio")
        vr.definition_set_class("VoiceRecognizer")
        vr.definition_set_version("1.0.0")
        vr.input_create("target_word", igs.STRING_T, "")
        vr.input_create("game_state", igs.STRING_T, STATE_IDLE)
        vr.output_create("recognized_word", igs.STRING_T, "")
        vr.output_create("speech_confidence", igs.DOUBLE_T, 0.0)
        vr.output_create("speech_latency_ms", igs.INTEGER_T, 0)
        vr.attribute_create("language", igs.STRING_T, "fr-FR")
        vr.attribute_create("mock_mode", igs.BOOL_T, True)
        vr.mapping_add("target_word", "GameEngine", "current_word_p1")
        vr.mapping_add("game_state", "GameEngine", "game_state")
        vr.activate()
        self._voice_agent = vr
        self._extra_agents.append(vr)

    def _setup_remote_p2_agent(self) -> None:
        igs.agent_set_name("Player2")
        igs.definition_set_package("lexisiege::input")
        igs.definition_set_class("TypingClient")
        igs.definition_set_version("1.0.0")
        igs.input_create("target_word", igs.STRING_T, "")
        igs.input_create("game_state", igs.STRING_T, STATE_IDLE)
        igs.output_create("typed_word", igs.STRING_T, "")
        igs.output_create("keystroke_error", igs.IMPULSION_T, None)
        igs.attribute_create("player_id", igs.STRING_T, "P2")
        igs.attribute_create("player_name", igs.STRING_T, "Joueur 2")
        igs.observe_input("target_word", self._remote_p2_on_target, None)
        igs.observe_input("game_state", self._remote_p2_on_state, None)
        igs.mapping_add("target_word", "GameEngine", "current_word_p2")
        igs.mapping_add("game_state", "GameEngine", "game_state")

    def _remote_p2_on_target(self, _iop: int, _n: str, _vt: int, val: Any, _d: Any) -> None:
        if isinstance(val, str):
            self._p2_word_start = time.monotonic()
            if self._on_remote_p2_target is not None:
                self._on_remote_p2_target(val.strip())

    def _remote_p2_on_state(self, _iop: int, _n: str, _vt: int, val: Any, _d: Any) -> None:
        if isinstance(val, str) and self._on_remote_p2_state is not None:
            self._on_remote_p2_state(val.strip())

    # ------------------------------------------------------------------
    # Actions déclenchées par l'UI macOS
    # ------------------------------------------------------------------
    def start_game(self, mode: str, difficulty: str = "medium") -> None:
        if not self._started or self._role != "host":
            return
        self._start_mode(mode, difficulty)

    def stop_game(self) -> None:
        if not self._started or self._role != "host":
            return
        with self._logic_lock:
            res = self.logic.stop_game()
        self._publish_state(res, reset_board=True)

    def send_chat_command(self, raw_cmd: str) -> None:
        if not self._started or self._role != "host":
            return
        self._ge_on_chat_feedback(0, "chat_feedback", 0, raw_cmd, None)

    def submit_p1(self, text: str) -> None:
        cleaned = text.strip()
        if not cleaned or not self._started:
            return
        elapsed = max(100, int((time.monotonic() - self._p1_word_start) * 1000))
        if self._p1_agent is not None:
            self._p1_agent.output_set_string("typed_word", f"{cleaned}|{elapsed}")

    def emit_p1_error(self) -> None:
        if self._started and self._p1_agent is not None:
            self._p1_agent.output_set_impulsion("keystroke_error")

    def submit_p2(self, text: str) -> None:
        cleaned = text.strip()
        if not cleaned or not self._started:
            return
        elapsed = max(100, int((time.monotonic() - self._p2_word_start) * 1000))
        if self._role == "client_p2":
            igs.output_set_string("typed_word", f"{cleaned}|{elapsed}")
        elif self._p2_agent is not None:
            self._p2_agent.output_set_string("typed_word", f"{cleaned}|{elapsed}")

    def emit_p2_error(self) -> None:
        if not self._started:
            return
        if self._role == "client_p2":
            igs.output_set_impulsion("keystroke_error")
        elif self._p2_agent is not None:
            self._p2_agent.output_set_impulsion("keystroke_error")

    def submit_vocal(self, word: str, confidence: float = 0.95) -> None:
        cleaned = word.strip()
        if not cleaned or not self._started or self._voice_agent is None:
            return
        latency = max(100, int((time.monotonic() - self._voice_word_start) * 1000))
        self._voice_agent.output_set_double("speech_confidence", confidence)
        self._voice_agent.output_set_int("speech_latency_ms", latency)
        self._voice_agent.output_set_string("recognized_word", f"{cleaned}|{confidence:.2f}|{latency}")

    # ------------------------------------------------------------------
    # Logique GameEngine & Publication
    # ------------------------------------------------------------------
    def _publish_state(self, result: GameTurnResult, reset_board: bool = False) -> None:
        with self._logic_lock:
            snap = self.logic.to_hud_snapshot()
            state = self.logic.state
            w_p1 = self.logic.players["P1"].target_word
            w_p2 = self.logic.players["P2"].target_word
            bg = self.logic.preferred_bg_color()
            diff = self.logic.difficulty

        igs.output_set_string("game_state", state)
        igs.output_set_string("current_word_p1", w_p1)
        igs.output_set_string("current_word_p2", w_p2)
        igs.output_set_string("hud_snapshot_json", json.dumps(snap, ensure_ascii=False))
        igs.output_set_string("wb_bg_color", bg)
        igs.output_set_string("wb_title", f"LexiSiege — {state}")
        igs.output_set_bool("wb_labels_visible", False)

        if reset_board:
            igs.output_set_impulsion("wb_clear")

        if result.chat_announcement:
            igs.output_set_string("wb_chat_msg", result.chat_announcement)
            self._emit_log(result.chat_announcement)

        if result.request_next_for:
            for pid in result.request_next_for:
                igs.service_call("WordBank", "request_word", (pid, diff), pid)

        if result.victory:
            igs.service_call("WhiteboardRenderer", "capture_victory_snapshot", (), "")

        self._emit_snapshot(snap)

    def _start_mode(self, mode: str, difficulty: str) -> None:
        with self._logic_lock:
            res = self.logic.start_game(mode, difficulty)
        if res.accepted:
            self._publish_state(res, reset_board=True)
        elif res.chat_announcement:
            igs.output_set_string("wb_chat_msg", res.chat_announcement)
            self._emit_log(res.chat_announcement)

    def _ge_on_agent_event(self, event: int, _uuid: str, name: str, _data: Any, _my: Any) -> None:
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

    def _ge_on_base_damage(self, _iop: int, _n: str, _vt: int, val: Any, _d: Any) -> None:
        if isinstance(val, int) and val > 0:
            with self._logic_lock:
                self.logic.base_damage = val

    def _ge_on_mode_command(self, _iop: int, _n: str, _vt: int, val: Any, _d: Any) -> None:
        if not isinstance(val, str) or not val.strip():
            return
        cmd = val.strip().lower()
        if cmd in ("stop", "reset"):
            self.stop_game()
            return
        parts = cmd.split()
        diff = parts[1] if len(parts) > 1 else "medium"
        self._start_mode(parts[0], diff)

    def _ge_on_chat_feedback(self, _iop: int, _n: str, _vt: int, val: Any, _d: Any) -> None:
        if not isinstance(val, str):
            return
        parsed = parse_chat_command(val)
        if not parsed:
            return
        cmd, diff = parsed
        if cmd == "help":
            msg = "Commandes : !solo [easy|medium|hard], !1v1, !vocal, !stop"
            igs.output_set_string("wb_chat_msg", msg)
            self._emit_log(msg)
        elif cmd in ("stop", "reset"):
            self.stop_game()
        else:
            self._start_mode(cmd, diff)

    def _ge_handle_typing(self, player_id: str, raw: Any) -> None:
        if not isinstance(raw, str) or not raw.strip():
            return
        word, elapsed = parse_word_payload(raw)
        with self._logic_lock:
            res = self.logic.submit_typing(player_id, word, elapsed)
        if res.accepted:
            self._publish_state(res)

    def _ge_on_p1_attempt(self, _iop: int, _n: str, _vt: int, val: Any, _d: Any) -> None:
        self._ge_handle_typing("P1", val)

    def _ge_on_p2_attempt(self, _iop: int, _n: str, _vt: int, val: Any, _d: Any) -> None:
        self._ge_handle_typing("P2", val)

    def _ge_on_vocal_recognized(self, _iop: int, _n: str, _vt: int, val: Any, _d: Any) -> None:
        if not isinstance(val, str) or not val.strip():
            return
        word, conf, latency = parse_vocal_payload(val)
        with self._logic_lock:
            res = self.logic.submit_vocal(word, conf, latency)
        if res.accepted:
            self._publish_state(res)

    def _ge_svc_start_game(
        self, _sender: str, _uuid: str, _svc: str, args: tuple, _token: str, _d: Any
    ) -> None:
        mode = str(args[0]) if len(args) > 0 and args[0] else "solo"
        diff = str(args[1]) if len(args) > 1 and args[1] else "medium"
        self._start_mode(mode, diff)

    def _ge_svc_stop_game(
        self, _sender: str, _uuid: str, _svc: str, _args: tuple, _token: str, _d: Any
    ) -> None:
        self.stop_game()

    def _ge_svc_submit_word(
        self, _sender: str, _uuid: str, _svc: str, args: tuple, _token: str, _d: Any
    ) -> None:
        if len(args) < 2:
            return
        pid = str(args[0])
        word = str(args[1])
        elapsed = int(args[2]) if len(args) > 2 else 1200
        with self._logic_lock:
            res = self.logic.submit_typing(pid, word, elapsed)
        if res.accepted:
            self._publish_state(res)

    def _ge_svc_word_assigned(
        self, _sender: str, _uuid: str, _svc: str, args: tuple, _token: str, _d: Any
    ) -> None:
        if len(args) < 3:
            return
        pid, word, weight = str(args[0]), str(args[1]), int(args[2])
        with self._logic_lock:
            self.logic.assign_word(pid, word, weight)
            snap = self.logic.to_hud_snapshot()
        if pid == "P1":
            self._p1_word_start = time.monotonic()
            self._voice_word_start = time.monotonic()
            igs.output_set_string("current_word_p1", word)
        elif pid == "P2":
            self._p2_word_start = time.monotonic()
            igs.output_set_string("current_word_p2", word)
        igs.output_set_string("hud_snapshot_json", json.dumps(snap, ensure_ascii=False))
        self._emit_snapshot(snap)

    # ------------------------------------------------------------------
    # WordBank
    # ------------------------------------------------------------------
    def _wb_on_request_word(
        self, agent: Any, sender: str, _uuid: str, _svc: str, args: tuple, token: str, _d: Any
    ) -> None:
        pid = str(args[0]) if len(args) > 0 and args[0] else "P1"
        diff = str(args[1]).lower() if len(args) > 1 and args[1] else "medium"
        with self._logic_lock:
            word, weight = self.selector.pick_word(diff, player_id=pid)
        agent.output_set_string("next_word", word)
        agent.output_set_int("word_weight", weight)
        agent.service_call(sender, "word_assigned", (pid, word, weight), token or "")

    # ------------------------------------------------------------------
    # WhiteboardRenderer
    # ------------------------------------------------------------------
    def _wr_on_agent_event(
        self, agent: Any, event: int, _uuid: str, name: str, _data: Any, _my: Any
    ) -> None:
        if name != "Whiteboard":
            return
        if event == igs.AGENT_KNOWS_US:
            self._emit_wb_status(True)
            self._emit_log("Whiteboard connecté sur le bus Ingescape.")
            agent.service_call("Whiteboard", "hideLabels", (), "")
            agent.service_call("Whiteboard", "getWhiteboardSize", (), "")
            agent.service_call("Whiteboard", "chatAs", ("Arbitre", "Interface graphique connectée."), "")
            self._wr_render(full_reset=True)
        elif event == igs.AGENT_EXITED:
            self._emit_wb_status(False)
            self._emit_log("Whiteboard déconnecté.")

    def _wr_on_wb_width(self, _ag: Any, _iop: int, _n: str, _vt: int, val: Any, _d: Any) -> None:
        if isinstance(val, int) and val > 0:
            with self._render_lock:
                self._wb_width = val
            self._wr_render()

    def _wr_on_wb_height(self, _ag: Any, _iop: int, _n: str, _vt: int, val: Any, _d: Any) -> None:
        if isinstance(val, int) and val > 0:
            with self._render_lock:
                self._wb_height = val
            self._wr_render()

    def _wr_on_wb_error(self, ag: Any, _iop: int, _n: str, _vt: int, val: Any, _d: Any) -> None:
        if isinstance(val, str) and val.strip():
            self._emit_log(f"[Whiteboard] ui_error : {val}")
            ag.output_set_string("render_status", f"ERROR: {val}")

    def _wr_on_snapshot(self, _ag: Any, _iop: int, _n: str, _vt: int, val: Any, _d: Any) -> None:
        if not isinstance(val, str) or not val.strip():
            return
        try:
            parsed = json.loads(val)
        except json.JSONDecodeError:
            return
        if not isinstance(parsed, dict):
            return
        with self._render_lock:
            mode_changed = parsed.get("state") != self._last_snapshot.get("state")
            self._last_snapshot = parsed
        self._wr_render(full_reset=mode_changed)

    def _wr_render(self, full_reset: bool = False) -> None:
        if not self._wb_online or self._renderer_agent is None:
            return
        ag = self._renderer_agent
        with self._render_lock:
            if full_reset:
                self._diff.reset()
                self._element_ids.clear()
                self._pending.clear()
                ag.service_call("Whiteboard", "clear", (), "")
                ag.service_call("Whiteboard", "hideLabels", (), "")
            desired = build_scene_layout(self._last_snapshot, self._wb_width, self._wb_height)
            commands = self._diff.diff(desired)
        ag.output_set_string("render_status", "RENDERING")
        for cmd in commands:
            self._wr_dispatch(cmd)
        ag.output_set_string("render_status", "READY")

    def _wr_dispatch(self, cmd: RenderCommand) -> None:
        ag = self._renderer_agent
        if ag is None:
            return
        if cmd.op in ("addShape", "addText"):
            ag.service_call("Whiteboard", cmd.op, cmd.args, cmd.key)
            return
        elem_id = self._element_ids.get(cmd.key)
        if elem_id is None:
            self._pending.setdefault(cmd.key, []).append(cmd)
            return
        if cmd.op == "remove":
            ag.service_call("Whiteboard", "remove", (elem_id,), cmd.key)
            self._element_ids.pop(cmd.key, None)
        else:
            ag.service_call("Whiteboard", cmd.op, (elem_id, *cmd.args), cmd.key)

    def _wr_svc_element_created(
        self, _ag: Any, _s: str, _u: str, _svc: str, args: tuple, token: str, _d: Any
    ) -> None:
        if not args or not token:
            return
        self._element_ids[token] = int(args[0])
        for cmd in self._pending.pop(token, []):
            self._wr_dispatch(cmd)

    def _wr_svc_wb_size_result(
        self, _ag: Any, _s: str, _u: str, _svc: str, args: tuple, _token: str, _d: Any
    ) -> None:
        if len(args) >= 2:
            with self._render_lock:
                self._wb_width = int(args[0]) or 800
                self._wb_height = int(args[1]) or 600
            self._wr_render()

    def _wr_svc_force_redraw(
        self, _ag: Any, _s: str, _u: str, _svc: str, _args: tuple, _token: str, _d: Any
    ) -> None:
        self._wr_render(full_reset=True)

    def _wr_svc_capture_snapshot(
        self, ag: Any, _s: str, _u: str, _svc: str, _args: tuple, _token: str, _d: Any
    ) -> None:
        if self._wb_online:
            ag.service_call("Whiteboard", "snapshot", (), "victory")

    def _wr_svc_noop(
        self, _ag: Any, _s: str, _u: str, _svc: str, _args: tuple, _token: str, _d: Any
    ) -> None:
        pass
