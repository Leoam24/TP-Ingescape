"""Agent Ingescape TypingClient : saisie clavier temps réel (GUI Tkinter ou CLI)."""

from __future__ import annotations

import threading
import time

from src.common.config import STATE_DUEL_1V1, STATE_IDLE, STATE_SOLO_BOSS
from src.common.igs_helpers import (
    build_base_arg_parser,
    require_ingescape,
    safe_mapping_add,
    start_agent,
)

try:
    import ingescape as igs
except ImportError:  # pragma: no cover
    igs = None  # type: ignore[assignment]


class TypingClientAgent:
    """Gère la saisie clavier d'un joueur et publie `typed_word` / `keystroke_error`."""

    def __init__(self, player_id: str = "P1", player_name: str = "Joueur 1") -> None:
        self.player_id = player_id.upper()
        self.player_name = player_name
        self.target_word = ""
        self.game_state = STATE_IDLE
        self._word_started_at = time.monotonic()
        self._lock = threading.Lock()

    def register(self, agent_name: str) -> None:
        """Déclare les ports IOP et attributs de l'agent TypingClient."""
        require_ingescape()
        igs.agent_set_name(agent_name)
        igs.definition_set_package("lexisiege::input")
        igs.definition_set_class("TypingClient")
        igs.definition_set_version("1.0.0")
        igs.definition_set_description("Agent de capture clavier joueur")

        igs.input_create("target_word", igs.STRING_T, "")
        igs.input_create("game_state", igs.STRING_T, STATE_IDLE)
        igs.output_create("typed_word", igs.STRING_T, "")
        igs.output_create("keystroke_error", igs.IMPULSION_T, None)
        igs.attribute_create("player_id", igs.STRING_T, self.player_id)
        igs.attribute_create("player_name", igs.STRING_T, self.player_name)

        igs.observe_input("target_word", self._on_target_word, None)
        igs.observe_input("game_state", self._on_game_state, None)

        word_out = "current_word_p1" if self.player_id == "P1" else "current_word_p2"
        safe_mapping_add("target_word", "GameEngine", word_out)
        safe_mapping_add("game_state", "GameEngine", "game_state")

    def _on_target_word(
        self, _iop_type: int, _name: str, _vtype: int, value: object, _data: object
    ) -> None:
        if isinstance(value, str):
            with self._lock:
                self.target_word = value.strip()
                self._word_started_at = time.monotonic()

    def _on_game_state(
        self, _iop_type: int, _name: str, _vtype: int, value: object, _data: object
    ) -> None:
        if isinstance(value, str):
            with self._lock:
                self.game_state = value.strip()

    def is_typing_active(self) -> bool:
        with self._lock:
            return self.game_state in (STATE_SOLO_BOSS, STATE_DUEL_1V1)

    def submit_attempt(self, text: str) -> None:
        """Publie la tentative avec le temps de frappe mesuré en millisecondes."""
        with self._lock:
            elapsed_ms = max(100, int((time.monotonic() - self._word_started_at) * 1000))
        cleaned = text.strip()
        if cleaned:
            igs.output_set_string("typed_word", f"{cleaned}|{elapsed_ms}")

    def emit_keystroke_error(self) -> None:
        """Signale une faute de frappe instantanée sur le bus Ingescape."""
        igs.output_set_impulsion("keystroke_error")


def _run_cli_loop(client: TypingClientAgent, stop_event: threading.Event) -> None:
    print(f"[{client.player_id}] Mode CLI prêt. Tapez le mot affiché puis Entrée (Ctrl+C pour quitter).")
    last_shown = ""
    while not stop_event.is_set() and igs.is_started():
        with client._lock:
            target = client.target_word
            state = client.game_state
        if target and target != last_shown and state in (STATE_SOLO_BOSS, STATE_DUEL_1V1):
            print(f"\n[{client.player_id}] Mot cible -> {target}")
            last_shown = target
        try:
            entered = input("> ").strip()
        except EOFError:
            break
        if entered:
            client.submit_attempt(entered)


def _run_tk_loop(client: TypingClientAgent, stop_event: threading.Event) -> None:
    import tkinter as tk

    root = tk.Tk()
    root.title(f"LexiSiege — {client.player_name} ({client.player_id})")
    root.geometry("460x220")
    root.configure(bg="#0F172A")

    state_var = tk.StringVar(value=f"État : {client.game_state}")
    target_var = tk.StringVar(value="En attente d'une partie...")
    entry_var = tk.StringVar()

    tk.Label(
        root, textvariable=state_var, fg="#94A3B8", bg="#0F172A", font=("Segoe UI", 10)
    ).pack(pady=(12, 4))
    target_lbl = tk.Label(
        root, textvariable=target_var, fg="#38BDF8", bg="#0F172A", font=("Consolas", 24, "bold")
    )
    target_lbl.pack(pady=8)

    entry = tk.Entry(
        root, textvariable=entry_var, font=("Consolas", 18), justify="center", width=24
    )
    entry.pack(pady=10)
    entry.focus_set()

    last_word = {"val": "", "errored": False}

    def on_key_change(*_args: object) -> None:
        typed = entry_var.get()
        with client._lock:
            target = client.target_word
        if not target or not client.is_typing_active():
            return
        if target.startswith(typed):
            entry.configure(fg="#16A34A")
            last_word["errored"] = False
            if typed == target:
                client.submit_attempt(typed)
                entry_var.set("")
        else:
            entry.configure(fg="#DC2626")
            if not last_word["errored"]:
                client.emit_keystroke_error()
                last_word["errored"] = True

    def on_enter(_event: object) -> None:
        typed = entry_var.get().strip()
        if typed and client.is_typing_active():
            client.submit_attempt(typed)
            entry_var.set("")

    entry_var.trace_add("write", on_key_change)
    entry.bind("<Return>", on_enter)

    def poll_ui() -> None:
        if stop_event.is_set() or not igs.is_started():
            root.destroy()
            return
        with client._lock:
            target = client.target_word
            state = client.game_state
        state_var.set(f"{client.player_name} ({client.player_id}) — {state}")
        if target != last_word["val"]:
            last_word["val"] = target
            last_word["errored"] = False
            entry_var.set("")
        target_var.set(target if target and client.is_typing_active() else "En attente...")
        root.after(80, poll_ui)

    root.protocol("WM_DELETE_WINDOW", stop_event.set)
    root.after(80, poll_ui)
    root.mainloop()


def main() -> None:
    parser = build_base_arg_parser("Agent TypingClient pour LexiSiege", "Player1")
    parser.add_argument("--player", choices=("P1", "P2"), default="P1", help="Identifiant joueur")
    parser.add_argument("--player-name", default=None, help="Nom affiché du joueur")
    parser.add_argument("--cli", action="store_true", help="Force le mode terminal sans fenêtre")
    args = parser.parse_args()

    agent_name = args.name if args.name != "Player1" or args.player == "P1" else "Player2"
    p_name = args.player_name or ("Joueur 1" if args.player == "P1" else "Joueur 2")

    client = TypingClientAgent(player_id=args.player, player_name=p_name)
    client.register(agent_name)
    stop_event = start_agent(
        agent_name, device=args.device, port=args.port, ip_address=args.ip, verbose=args.verbose
    )

    try:
        if args.cli:
            _run_cli_loop(client, stop_event)
        else:
            try:
                _run_tk_loop(client, stop_event)
            except Exception:
                _run_cli_loop(client, stop_event)
    finally:
        stop_event.set()
        if igs.is_started():
            igs.stop()


if __name__ == "__main__":
    main()
