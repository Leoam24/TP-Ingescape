"""Agent Ingescape WhiteboardRenderer : pilote les services du Whiteboard."""

from __future__ import annotations

import json
import threading
from typing import Dict, List

from src.common.igs_helpers import (
    build_base_arg_parser,
    require_ingescape,
    run_event_loop,
    safe_mapping_add,
    start_agent,
)
from src.whiteboard_renderer.scene import RenderCommand, WhiteboardSceneDiff, build_scene_layout

try:
    import ingescape as igs
except ImportError:  # pragma: no cover
    igs = None  # type: ignore[assignment]


class WhiteboardRendererAgent:
    """Maintient la correspondance clé logique <-> elementId et applique le diff."""

    def __init__(self) -> None:
        self._diff = WhiteboardSceneDiff()
        self._element_ids: Dict[str, int] = {}
        self._pending: Dict[str, List[RenderCommand]] = {}
        self._last_snapshot: Dict[str, object] = {}
        self._wb_width = 800
        self._wb_height = 600
        self._whiteboard_online = False
        self._lock = threading.Lock()

    def register(self, agent_name: str = "WhiteboardRenderer") -> None:
        require_ingescape()
        igs.agent_set_name(agent_name)
        igs.definition_set_package("lexisiege::ui")
        igs.definition_set_class("WhiteboardRenderer")
        igs.definition_set_version("1.0.0")
        igs.definition_set_description("Moteur de rendu graphique incremental sur Whiteboard")

        igs.input_create("hud_snapshot_json", igs.STRING_T, "{}")
        igs.input_create("wb_width", igs.INTEGER_T, 800)
        igs.input_create("wb_height", igs.INTEGER_T, 600)
        igs.input_create("wb_last_action", igs.STRING_T, "")
        igs.input_create("wb_ui_error", igs.STRING_T, "")
        igs.output_create("render_status", igs.STRING_T, "READY")

        igs.observe_input("hud_snapshot_json", self._on_snapshot, None)
        igs.observe_input("wb_width", self._on_wb_width, None)
        igs.observe_input("wb_height", self._on_wb_height, None)
        igs.observe_input("wb_ui_error", self._on_wb_error, None)
        igs.observe_agent_events(self._on_agent_event, None)

        # Services exposés et réponses Whiteboard
        igs.service_init("force_redraw", self._svc_force_redraw, None)
        igs.service_init("capture_victory_snapshot", self._svc_capture_snapshot, None)

        igs.service_init("elementCreated", self._svc_element_created, None)
        igs.service_arg_add("elementCreated", "elementId", igs.INTEGER_T)

        igs.service_init("getWhiteboardSizeResult", self._svc_wb_size_result, None)
        igs.service_arg_add("getWhiteboardSizeResult", "width", igs.INTEGER_T)
        igs.service_arg_add("getWhiteboardSizeResult", "height", igs.INTEGER_T)

        igs.service_init("snapshotResult", self._svc_snapshot_result, None)
        igs.service_arg_add("snapshotResult", "base64Png", igs.DATA_T)

        igs.service_init("actionResult", self._svc_action_result, None)
        igs.service_arg_add("actionResult", "succeeded", igs.BOOL_T)

        safe_mapping_add("hud_snapshot_json", "GameEngine", "hud_snapshot_json")
        safe_mapping_add("wb_width", "Whiteboard", "whiteboardWidth")
        safe_mapping_add("wb_height", "Whiteboard", "whiteboardHeight")
        safe_mapping_add("wb_last_action", "Whiteboard", "lastAction")
        safe_mapping_add("wb_ui_error", "Whiteboard", "ui_error")

    def _on_agent_event(
        self, event: int, _uuid: str, name: str, _data: object, _my_data: object
    ) -> None:
        if name != "Whiteboard":
            return
        if event == igs.AGENT_KNOWS_US:
            self._whiteboard_online = True
            igs.service_call("Whiteboard", "hideLabels", (), "")
            igs.service_call("Whiteboard", "getWhiteboardSize", (), "")
            igs.service_call("Whiteboard", "chatAs", ("Arbitre", "Interface graphique connectée."), "")
            self._render_current(full_reset=True)
        elif event == igs.AGENT_EXITED:
            self._whiteboard_online = False

    def _on_wb_width(
        self, _iop_type: int, _name: str, _vtype: int, value: object, _data: object
    ) -> None:
        if isinstance(value, int) and value > 0:
            with self._lock:
                self._wb_width = value
            self._render_current()

    def _on_wb_height(
        self, _iop_type: int, _name: str, _vtype: int, value: object, _data: object
    ) -> None:
        if isinstance(value, int) and value > 0:
            with self._lock:
                self._wb_height = value
            self._render_current()

    def _on_wb_error(
        self, _iop_type: int, _name: str, _vtype: int, value: object, _data: object
    ) -> None:
        if isinstance(value, str) and value.strip():
            igs.warn(f"[WhiteboardRenderer] ui_error Whiteboard : {value}")
            igs.output_set_string("render_status", f"ERROR: {value}")

    def _on_snapshot(
        self, _iop_type: int, _name: str, _vtype: int, value: object, _data: object
    ) -> None:
        if not isinstance(value, str) or not value.strip():
            return
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError as exc:
            igs.warn(f"[WhiteboardRenderer] JSON snapshot invalide : {exc}")
            return
        if not isinstance(parsed, dict):
            return

        with self._lock:
            mode_changed = parsed.get("state") != self._last_snapshot.get("state")
            self._last_snapshot = parsed
        self._render_current(full_reset=mode_changed)

    def _render_current(self, full_reset: bool = False) -> None:
        if not self._whiteboard_online:
            return
        with self._lock:
            if full_reset:
                self._diff.reset()
                self._element_ids.clear()
                self._pending.clear()
                igs.service_call("Whiteboard", "clear", (), "")
                igs.service_call("Whiteboard", "hideLabels", (), "")

            desired = build_scene_layout(self._last_snapshot, self._wb_width, self._wb_height)
            commands = self._diff.diff(desired)

        igs.output_set_string("render_status", "RENDERING")
        for cmd in commands:
            self._dispatch_command(cmd)
        igs.output_set_string("render_status", "READY")

    def _dispatch_command(self, cmd: RenderCommand) -> None:
        if cmd.op in ("addShape", "addText"):
            igs.service_call("Whiteboard", cmd.op, cmd.args, cmd.key)
            return

        elem_id = self._element_ids.get(cmd.key)
        if elem_id is None:
            # L'ID Whiteboard n'est pas encore revenu de elementCreated : mise en file
            self._pending.setdefault(cmd.key, []).append(cmd)
            return

        if cmd.op == "remove":
            igs.service_call("Whiteboard", "remove", (elem_id,), cmd.key)
            self._element_ids.pop(cmd.key, None)
        else:
            igs.service_call("Whiteboard", cmd.op, (elem_id, *cmd.args), cmd.key)

    def _svc_element_created(
        self, _sender: str, _uuid: str, _svc: str, arguments: tuple, token: str, _data: object
    ) -> None:
        if not arguments or not token:
            return
        elem_id = int(arguments[0])
        self._element_ids[token] = elem_id
        queued = self._pending.pop(token, [])
        for cmd in queued:
            self._dispatch_command(cmd)

    def _svc_wb_size_result(
        self, _sender: str, _uuid: str, _svc: str, arguments: tuple, _token: str, _data: object
    ) -> None:
        if len(arguments) >= 2:
            with self._lock:
                self._wb_width = int(arguments[0]) or 800
                self._wb_height = int(arguments[1]) or 600
            self._render_current()

    def _svc_snapshot_result(
        self, _sender: str, _uuid: str, _svc: str, arguments: tuple, _token: str, _data: object
    ) -> None:
        if arguments:
            size = len(str(arguments[0]))
            igs.info(f"[WhiteboardRenderer] Snapshot de victoire capturé ({size} octets base64).")

    def _svc_action_result(
        self, _sender: str, _uuid: str, _svc: str, _arguments: tuple, _token: str, _data: object
    ) -> None:
        pass

    def _svc_force_redraw(
        self, _sender: str, _uuid: str, _svc: str, _arguments: tuple, _token: str, _data: object
    ) -> None:
        self._render_current(full_reset=True)

    def _svc_capture_snapshot(
        self, _sender: str, _uuid: str, _svc: str, _arguments: tuple, _token: str, _data: object
    ) -> None:
        if self._whiteboard_online:
            igs.service_call("Whiteboard", "snapshot", (), "victory")


def main() -> None:
    parser = build_base_arg_parser("Agent WhiteboardRenderer pour LexiSiege", "WhiteboardRenderer")
    args = parser.parse_args()
    agent = WhiteboardRendererAgent()
    agent.register(args.name)
    stop_event = start_agent(
        args.name, device=args.device, port=args.port, ip_address=args.ip, verbose=args.verbose
    )
    run_event_loop(stop_event)


if __name__ == "__main__":
    main()
