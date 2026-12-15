"""Interface graphique macOS tout-en-un pour LexiSiege (Ingescape v4)."""

from __future__ import annotations

import argparse
import os
import queue
import subprocess
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any, Callable, Dict, List, Optional, Tuple

from src.common.config import (
    DEFAULT_PORT,
    DIFFICULTIES,
    STATE_DUEL_1V1,
    STATE_GAME_OVER,
    STATE_IDLE,
    STATE_SOLO_BOSS,
    STATE_VOCAL_TRAINING,
    THEME,
)
from src.mac_app.platform import MacIngescapePlatform
from src.whiteboard_renderer.scene import hp_color

CIRCLE_APP_PATHS = (
    "/Applications/Ingescape Circle v4/Ingescape-Circle.app",
    "/Applications/Ingescape Circle v4.app",
)

# Palette sombre moderne
BG_APP = "#0B1120"
BG_HEADER = "#111A2E"
BG_SUBBAR = "#162036"
BG_CARD = "#131C31"
BG_INPUT = "#0A1020"
BORDER = "#24324D"
FG_PRIMARY = "#F8FAFC"
FG_SECONDARY = "#94A3B8"
FG_DIM = "#64748B"


def _darken(hex_color: str, factor: float = 0.85) -> str:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return hex_color
    r = max(0, min(255, int(int(h[0:2], 16) * factor)))
    g = max(0, min(255, int(int(h[2:4], 16) * factor)))
    b = max(0, min(255, int(int(h[4:6], 16) * factor)))
    return f"#{r:02x}{g:02x}{b:02x}"


def _lighten(hex_color: str, factor: float = 1.15) -> str:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return hex_color
    r = max(0, min(255, int(int(h[0:2], 16) * factor)))
    g = max(0, min(255, int(int(h[2:4], 16) * factor)))
    b = max(0, min(255, int(int(h[4:6], 16) * factor)))
    return f"#{r:02x}{g:02x}{b:02x}"


class PillButton(tk.Label):
    """Bouton plat coloré 100% compatible macOS (contourne le fond blanc Aqua de tk.Button)."""

    def __init__(
        self,
        parent: tk.Widget,
        text: str,
        bg: str,
        command: Callable[[], Any],
        fg: str = FG_PRIMARY,
        padx: int = 12,
        pady: int = 5,
        font: Tuple[Any, ...] = ("Helvetica Neue", 11, "bold"),
    ) -> None:
        self._base_bg = bg
        self._hover_bg = _lighten(bg, 1.14)
        self._press_bg = _darken(bg, 0.82)
        self._command = command
        super().__init__(
            parent,
            text=text,
            bg=bg,
            fg=fg,
            padx=padx,
            pady=pady,
            font=font,
            cursor="hand2",
            bd=0,
            highlightthickness=1,
            highlightbackground=_lighten(bg, 1.25),
        )
        self.bind("<Enter>", lambda _e: self.configure(bg=self._hover_bg))
        self.bind("<Leave>", lambda _e: self.configure(bg=self._base_bg))
        self.bind("<ButtonPress-1>", lambda _e: self.configure(bg=self._press_bg))
        self.bind("<ButtonRelease-1>", self._on_release)

    def _on_release(self, _event: Any) -> None:
        self.configure(bg=self._hover_bg)
        self._command()


class LexiSiegeMacApp:
    """Fenêtre principale macOS hébergeant les 6 agents Ingescape et l'Arène graphique."""

    def __init__(
        self,
        start_as_p2: bool = False,
        preferred_device: Optional[str] = None,
        preferred_port: int = DEFAULT_PORT,
    ) -> None:
        self.root = tk.Tk()
        self.root.title("LexiSiege — Arena Ingescape v4")
        self.root.geometry("1060x820")
        self.root.minsize(920, 720)
        self.root.configure(bg=BG_APP)

        self._events: queue.Queue[Tuple[str, Any]] = queue.Queue()
        self.platform = MacIngescapePlatform(
            on_snapshot=lambda snap: self._events.put(("snapshot", snap)),
            on_whiteboard_status=lambda online: self._events.put(("wb", online)),
            on_log=lambda msg: self._events.put(("log", msg)),
            on_remote_p2_target=lambda w: self._events.put(("remote_p2_target", w)),
            on_remote_p2_state=lambda st: self._events.put(("remote_p2_state", st)),
        )

        self._current_state = STATE_IDLE
        self._p1_target = ""
        self._p2_target = ""
        self._p1_errored = False
        self._p2_errored = False
        self._updating_entry = False
        self._last_snapshot: Dict[str, Any] = self.platform.current_snapshot()

        self._role_var = tk.StringVar(value="Client J2 (LAN)" if start_as_p2 else "Hôte complet")
        self._device_var = tk.StringVar(value="")
        self._port_var = tk.StringVar(value=str(preferred_port))
        self._diff_var = tk.StringVar(value="medium")
        self._chat_var = tk.StringVar(value="")

        self._p1_entry_var = tk.StringVar(value="")
        self._p2_entry_var = tk.StringVar(value="")
        self._vocal_entry_var = tk.StringVar(value="")

        self._build_ui()
        self._populate_devices(preferred_device)

        self._p1_entry_var.trace_add("write", self._on_p1_text_changed)
        self._p2_entry_var.trace_add("write", self._on_p2_text_changed)

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(40, self._poll_events)
        self.root.after(100, self._connect_platform)

    # ------------------------------------------------------------------
    # Construction de l'interface
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure(
            "Dark.TCombobox",
            fieldbackground=BG_INPUT,
            background=BG_CARD,
            foreground=FG_PRIMARY,
            arrowcolor=FG_SECONDARY,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            padding=4,
        )
        style.map(
            "Dark.TCombobox",
            fieldbackground=[("readonly", BG_INPUT)],
            foreground=[("readonly", FG_PRIMARY)],
            selectbackground=[("readonly", BG_INPUT)],
            selectforeground=[("readonly", FG_PRIMARY)],
        )

        # 1. Barre supérieure (réseau & outils)
        top = tk.Frame(self.root, bg=BG_HEADER, padx=14, pady=10)
        top.pack(fill=tk.X)

        tk.Label(
            top, text="LEXISIEGE", bg=BG_HEADER, fg="#38BDF8", font=("Helvetica Neue", 13, "bold")
        ).pack(side=tk.LEFT, padx=(0, 14))

        tk.Label(top, text="Rôle", bg=BG_HEADER, fg=FG_SECONDARY, font=("Helvetica Neue", 10)).pack(
            side=tk.LEFT
        )
        self._role_combo = ttk.Combobox(
            top,
            textvariable=self._role_var,
            values=("Hôte complet", "Client J2 (LAN)"),
            state="readonly",
            width=14,
            style="Dark.TCombobox",
        )
        self._role_combo.pack(side=tk.LEFT, padx=(5, 12))

        tk.Label(top, text="Réseau", bg=BG_HEADER, fg=FG_SECONDARY, font=("Helvetica Neue", 10)).pack(
            side=tk.LEFT
        )
        self._device_combo = ttk.Combobox(
            top,
            textvariable=self._device_var,
            state="readonly",
            width=10,
            style="Dark.TCombobox",
        )
        self._device_combo.pack(side=tk.LEFT, padx=(5, 12))

        tk.Label(top, text="Port", bg=BG_HEADER, fg=FG_SECONDARY, font=("Helvetica Neue", 10)).pack(
            side=tk.LEFT
        )
        tk.Entry(
            top,
            textvariable=self._port_var,
            width=6,
            bg=BG_INPUT,
            fg=FG_PRIMARY,
            insertbackground=FG_PRIMARY,
            relief=tk.FLAT,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor="#38BDF8",
            font=("Menlo", 11),
            justify="center",
        ).pack(side=tk.LEFT, padx=(5, 12), ipady=3)

        PillButton(top, "Reconnecter", "#2563EB", self._connect_platform).pack(side=tk.LEFT, padx=4)
        PillButton(top, "Circle v4", "#EA580C", self._launch_circle).pack(side=tk.LEFT, padx=4)

        self._wb_status_lbl = tk.Label(
            top,
            text="● Aperçu local",
            bg="#1F2937",
            fg=THEME["hp_warn"],
            padx=10,
            pady=4,
            font=("Helvetica Neue", 10, "bold"),
        )
        self._wb_status_lbl.pack(side=tk.RIGHT)

        tk.Frame(self.root, bg=BORDER, height=1).pack(fill=tk.X)

        # 2. Barre modes de jeu & chat
        modes = tk.Frame(self.root, bg=BG_SUBBAR, padx=14, pady=9)
        modes.pack(fill=tk.X)

        tk.Label(
            modes, text="Difficulté", bg=BG_SUBBAR, fg=FG_SECONDARY, font=("Helvetica Neue", 10)
        ).pack(side=tk.LEFT)
        ttk.Combobox(
            modes,
            textvariable=self._diff_var,
            values=DIFFICULTIES,
            state="readonly",
            width=8,
            style="Dark.TCombobox",
        ).pack(side=tk.LEFT, padx=(5, 14))

        PillButton(modes, "⚔  Solo (Boss)", "#7C3AED", lambda: self._start_mode("solo")).pack(
            side=tk.LEFT, padx=4
        )
        PillButton(modes, "🏰  1vs1 (Châteaux)", "#0284C7", lambda: self._start_mode("1v1")).pack(
            side=tk.LEFT, padx=4
        )
        PillButton(modes, "🎤  Vocal (Oral)", "#059669", lambda: self._start_mode("vocal")).pack(
            side=tk.LEFT, padx=4
        )
        PillButton(modes, "■  Stop", "#DC2626", self._stop_game).pack(side=tk.LEFT, padx=4)

        chat_frame = tk.Frame(modes, bg=BG_SUBBAR)
        chat_frame.pack(side=tk.RIGHT)
        tk.Label(
            chat_frame, text="Commande", bg=BG_SUBBAR, fg=FG_SECONDARY, font=("Helvetica Neue", 10)
        ).pack(side=tk.LEFT, padx=(0, 6))
        chat_entry = tk.Entry(
            chat_frame,
            textvariable=self._chat_var,
            width=16,
            bg=BG_INPUT,
            fg=FG_PRIMARY,
            insertbackground=FG_PRIMARY,
            relief=tk.FLAT,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor="#38BDF8",
            font=("Menlo", 11),
        )
        chat_entry.pack(side=tk.LEFT, ipady=3, padx=(0, 6))
        chat_entry.bind("<Return>", self._on_chat_submit)
        PillButton(chat_frame, "Envoyer", "#334155", self._on_chat_submit, padx=10, pady=4).pack(
            side=tk.LEFT
        )

        tk.Frame(self.root, bg=BORDER, height=1).pack(fill=tk.X)

        # 3. Arène graphique sombre
        arena_wrap = tk.Frame(self.root, bg=BG_APP, padx=14, pady=12)
        arena_wrap.pack(fill=tk.BOTH, expand=True)

        self._canvas = tk.Canvas(
            arena_wrap,
            bg=BG_CARD,
            highlightthickness=1,
            highlightbackground=BORDER,
            height=340,
        )
        self._canvas.pack(fill=tk.BOTH, expand=True)
        self._canvas.bind("<Configure>", lambda _e: self._render_arena_canvas())

        # 4. Panneaux de saisie (3 cartes élégantes)
        inputs_row = tk.Frame(self.root, bg=BG_APP, padx=14, pady=0)
        inputs_row.pack(fill=tk.X)
        inputs_row.columnconfigure(0, weight=1, uniform="cards")
        inputs_row.columnconfigure(1, weight=1, uniform="cards")
        inputs_row.columnconfigure(2, weight=1, uniform="cards")

        # Carte Joueur 1
        p1_card = self._make_card(inputs_row, "JOUEUR 1  •  CLAVIER", THEME["p1_primary"])
        p1_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self._p1_target_lbl = tk.Label(
            p1_card, text="En attente...", bg=BG_CARD, fg=THEME["p1_primary"], font=("Menlo", 20, "bold")
        )
        self._p1_target_lbl.pack(pady=(4, 8))
        self._p1_entry = self._make_entry(p1_card, self._p1_entry_var, THEME["p1_primary"])
        self._p1_entry.pack(fill=tk.X, ipady=6)
        self._p1_entry.bind("<Return>", self._on_p1_enter)
        self._p1_stats_lbl = tk.Label(
            p1_card,
            text="WPM 0.0  •  Précision 100%  •  Combo x1",
            bg=BG_CARD,
            fg=FG_SECONDARY,
            font=("Helvetica Neue", 10),
        )
        self._p1_stats_lbl.pack(pady=(8, 0))

        # Carte Joueur 2
        p2_card = self._make_card(inputs_row, "JOUEUR 2  •  1VS1 / LAN", THEME["p2_primary"])
        p2_card.grid(row=0, column=1, sticky="nsew", padx=6)
        self._p2_target_lbl = tk.Label(
            p2_card, text="En attente...", bg=BG_CARD, fg=THEME["p2_primary"], font=("Menlo", 20, "bold")
        )
        self._p2_target_lbl.pack(pady=(4, 8))
        self._p2_entry = self._make_entry(p2_card, self._p2_entry_var, THEME["p2_primary"])
        self._p2_entry.pack(fill=tk.X, ipady=6)
        self._p2_entry.bind("<Return>", self._on_p2_enter)
        self._p2_stats_lbl = tk.Label(
            p2_card,
            text="WPM 0.0  •  Précision 100%  •  Combo x1",
            bg=BG_CARD,
            fg=FG_SECONDARY,
            font=("Helvetica Neue", 10),
        )
        self._p2_stats_lbl.pack(pady=(8, 0))

        # Carte Vocal
        v_card = self._make_card(inputs_row, "VOCAL  •  ORAL / SIMULATION", "#34D399")
        v_card.grid(row=0, column=2, sticky="nsew", padx=(6, 0))
        self._vocal_target_lbl = tk.Label(
            v_card, text="En attente...", bg=BG_CARD, fg="#34D399", font=("Menlo", 20, "bold")
        )
        self._vocal_target_lbl.pack(pady=(4, 8))
        v_row = tk.Frame(v_card, bg=BG_CARD)
        v_row.pack(fill=tk.X)
        self._vocal_entry = self._make_entry(v_row, self._vocal_entry_var, "#34D399", font_size=14)
        self._vocal_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=6)
        self._vocal_entry.bind("<Return>", self._on_vocal_submit)
        PillButton(v_row, "Dire", "#059669", self._on_vocal_submit, padx=12, pady=6).pack(
            side=tk.LEFT, padx=(6, 0)
        )
        self._vocal_stats_lbl = tk.Label(
            v_card,
            text="Tapez le mot prononcé + Entrée",
            bg=BG_CARD,
            fg=FG_SECONDARY,
            font=("Helvetica Neue", 10),
        )
        self._vocal_stats_lbl.pack(pady=(8, 0))

        # 5. Journal d'événements
        log_wrap = tk.Frame(self.root, bg=BG_APP, padx=14, pady=12)
        log_wrap.pack(fill=tk.X)
        log_box = tk.Frame(
            log_wrap, bg=BG_HEADER, highlightthickness=1, highlightbackground=BORDER, padx=8, pady=6
        )
        log_box.pack(fill=tk.X)
        tk.Label(
            log_box,
            text="JOURNAL DE COMBAT",
            bg=BG_HEADER,
            fg=FG_DIM,
            font=("Helvetica Neue", 9, "bold"),
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 3))
        self._log_list = tk.Listbox(
            log_box,
            height=4,
            bg=BG_HEADER,
            fg="#CBD5E1",
            selectbackground="#1E3A5F",
            selectforeground=FG_PRIMARY,
            font=("Menlo", 10),
            relief=tk.FLAT,
            bd=0,
            highlightthickness=0,
        )
        self._log_list.pack(fill=tk.X)

    @staticmethod
    def _make_card(parent: tk.Widget, title: str, accent: str) -> tk.Frame:
        card = tk.Frame(
            parent,
            bg=BG_CARD,
            padx=14,
            pady=12,
            highlightthickness=1,
            highlightbackground=BORDER,
        )
        header = tk.Frame(card, bg=BG_CARD)
        header.pack(fill=tk.X)
        tk.Frame(header, bg=accent, width=4, height=14).pack(side=tk.LEFT, padx=(0, 8))
        tk.Label(
            header, text=title, bg=BG_CARD, fg=FG_SECONDARY, font=("Helvetica Neue", 9, "bold")
        ).pack(side=tk.LEFT)
        return card

    @staticmethod
    def _make_entry(
        parent: tk.Widget, var: tk.StringVar, focus_color: str, font_size: int = 16
    ) -> tk.Entry:
        return tk.Entry(
            parent,
            textvariable=var,
            font=("Menlo", font_size),
            justify="center",
            bg=BG_INPUT,
            fg=FG_PRIMARY,
            insertbackground=FG_PRIMARY,
            relief=tk.FLAT,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=focus_color,
        )

    def _populate_devices(self, preferred: Optional[str]) -> None:
        devices = self.platform.list_devices()
        values = list(devices) if devices else ["127.0.0.1"]
        self._device_combo["values"] = values
        if preferred and preferred in values:
            self._device_var.set(preferred)
        else:
            self._device_var.set(values[0])

    # ------------------------------------------------------------------
    # Connexion & Actions
    # ------------------------------------------------------------------
    def _connect_platform(self) -> None:
        role = "client_p2" if self._role_var.get() == "Client J2 (LAN)" else "host"
        device = self._device_var.get().strip()
        try:
            port = int(self._port_var.get().strip())
        except ValueError:
            port = DEFAULT_PORT
            self._port_var.set(str(port))

        try:
            self.platform.start(role=role, device=device, port=port)
            self._append_log(
                f"Prêt ({'Hôte 6 agents' if role == 'host' else 'Client J2'}) sur {device}:{port}."
            )
            self._render_arena_canvas()
        except Exception as exc:
            self._append_log(f"ERREUR : {exc}")
            messagebox.showerror("Erreur Ingescape", str(exc))

    def _launch_circle(self) -> None:
        for path in CIRCLE_APP_PATHS:
            if os.path.exists(path):
                subprocess.Popen(["open", path])
                self._append_log(f"Ouverture d'Ingescape Circle v4 ({os.path.basename(path)}).")
                return
        messagebox.showinfo(
            "Ingescape Circle v4",
            "Ingescape Circle v4 n'a pas été trouvé dans /Applications.",
        )

    def _start_mode(self, mode: str) -> None:
        if self.platform.role != "host":
            return
        self.platform.start_game(mode, self._diff_var.get())
        if mode in ("solo", "1v1"):
            self._p1_entry.focus_set()
        elif mode == "vocal":
            self._vocal_entry.focus_set()

    def _stop_game(self) -> None:
        self.platform.stop_game()

    def _on_chat_submit(self, _event: Any = None) -> None:
        raw = self._chat_var.get().strip()
        if not raw:
            return
        self._chat_var.set("")
        self.platform.send_chat_command(raw)

    # ------------------------------------------------------------------
    # Saisie Joueurs & Vocal
    # ------------------------------------------------------------------
    def _on_p1_text_changed(self, *_args: Any) -> None:
        if self._updating_entry:
            return
        typed = self._p1_entry_var.get()
        if not self._p1_target or self._current_state not in (STATE_SOLO_BOSS, STATE_DUEL_1V1):
            return
        if self._p1_target.startswith(typed):
            self._p1_entry.configure(fg="#22C55E")
            self._p1_errored = False
            if typed == self._p1_target:
                self.platform.submit_p1(typed)
                self._clear_entry(self._p1_entry_var)
        else:
            self._p1_entry.configure(fg="#EF4444")
            if not self._p1_errored:
                self.platform.emit_p1_error()
                self._p1_errored = True

    def _on_p1_enter(self, _event: Any = None) -> None:
        typed = self._p1_entry_var.get().strip()
        if typed and self._current_state in (STATE_SOLO_BOSS, STATE_DUEL_1V1):
            self.platform.submit_p1(typed)
            self._clear_entry(self._p1_entry_var)

    def _on_p2_text_changed(self, *_args: Any) -> None:
        if self._updating_entry:
            return
        typed = self._p2_entry_var.get()
        if not self._p2_target or self._current_state != STATE_DUEL_1V1:
            return
        if self._p2_target.startswith(typed):
            self._p2_entry.configure(fg="#22C55E")
            self._p2_errored = False
            if typed == self._p2_target:
                self.platform.submit_p2(typed)
                self._clear_entry(self._p2_entry_var)
        else:
            self._p2_entry.configure(fg="#EF4444")
            if not self._p2_errored:
                self.platform.emit_p2_error()
                self._p2_errored = True

    def _on_p2_enter(self, _event: Any = None) -> None:
        typed = self._p2_entry_var.get().strip()
        if typed and self._current_state == STATE_DUEL_1V1:
            self.platform.submit_p2(typed)
            self._clear_entry(self._p2_entry_var)

    def _on_vocal_submit(self, _event: Any = None) -> None:
        spoken = self._vocal_entry_var.get().strip()
        if spoken and self._current_state == STATE_VOCAL_TRAINING:
            self.platform.submit_vocal(spoken, 0.95)
            self._clear_entry(self._vocal_entry_var)

    def _clear_entry(self, var: tk.StringVar) -> None:
        self._updating_entry = True
        try:
            var.set("")
        finally:
            self._updating_entry = False

    # ------------------------------------------------------------------
    # Mise à jour UI & Rendu de l'Arène
    # ------------------------------------------------------------------
    def _poll_events(self) -> None:
        try:
            while True:
                kind, payload = self._events.get_nowait()
                if kind == "snapshot":
                    self._apply_snapshot(payload)
                elif kind == "wb":
                    self._apply_wb_status(bool(payload))
                elif kind == "log":
                    self._append_log(str(payload))
                elif kind == "remote_p2_target":
                    self._p2_target = str(payload)
                    self._p2_target_lbl.configure(text=self._p2_target or "En attente...")
                    self._clear_entry(self._p2_entry_var)
                elif kind == "remote_p2_state":
                    self._current_state = str(payload)
        except queue.Empty:
            pass
        self.root.after(40, self._poll_events)

    def _apply_wb_status(self, online: bool) -> None:
        if online:
            self._wb_status_lbl.configure(text="● WB Connecté", fg=THEME["hp_good"])
        else:
            self._wb_status_lbl.configure(text="● Aperçu local", fg=THEME["hp_warn"])

    def _apply_snapshot(self, snap: Dict[str, Any]) -> None:
        self._last_snapshot = snap
        self._current_state = str(snap.get("state", STATE_IDLE))

        p1 = snap.get("p1") or {}
        p2 = snap.get("p2") or {}

        new_p1 = str(p1.get("target_word", ""))
        if new_p1 != self._p1_target:
            self._p1_target = new_p1
            self._p1_errored = False
            self._clear_entry(self._p1_entry_var)
            self._p1_entry.configure(fg=FG_PRIMARY)

        new_p2 = str(p2.get("target_word", ""))
        if new_p2 != self._p2_target:
            self._p2_target = new_p2
            self._p2_errored = False
            self._clear_entry(self._p2_entry_var)
            self._p2_entry.configure(fg=FG_PRIMARY)

        if self._current_state in (STATE_SOLO_BOSS, STATE_DUEL_1V1):
            self._p1_target_lbl.configure(text=self._p1_target or "...")
        else:
            self._p1_target_lbl.configure(text="En attente...")

        if self._current_state == STATE_DUEL_1V1:
            self._p2_target_lbl.configure(text=self._p2_target or "...")
        else:
            self._p2_target_lbl.configure(text="En attente...")

        if self._current_state == STATE_VOCAL_TRAINING:
            self._vocal_target_lbl.configure(text=self._p1_target or "...")
            prog = int(p1.get("words_ok", 0))
            goal = int(snap.get("vocal_goal", 15))
            self._vocal_stats_lbl.configure(text=f"Progression : {prog} / {goal} mots")
        else:
            self._vocal_target_lbl.configure(text="En attente...")
            self._vocal_stats_lbl.configure(text="Tapez le mot prononcé + Entrée")

        p1_combo = int(p1.get("combo", 1))
        p1_streak = int(p1.get("streak", 0))
        self._p1_stats_lbl.configure(
            text=f"WPM {p1.get('wpm', 0.0)}  •  Précision {p1.get('accuracy', 100.0)}%  •  Combo x{p1_combo} ({p1_streak})"
        )

        p2_combo = int(p2.get("combo", 1))
        p2_streak = int(p2.get("streak", 0))
        self._p2_stats_lbl.configure(
            text=f"WPM {p2.get('wpm', 0.0)}  •  Précision {p2.get('accuracy', 100.0)}%  •  Combo x{p2_combo} ({p2_streak})"
        )
        self._render_arena_canvas()

    # ------------------------------------------------------------------
    # Primitives de dessin Arène (thème sombre épuré)
    # ------------------------------------------------------------------
    def _draw_round_rect(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        r: float = 12,
        fill: str = BG_CARD,
        outline: str = BORDER,
        width: float = 1.5,
    ) -> int:
        r = min(r, max(1.0, (x2 - x1) / 2), max(1.0, (y2 - y1) / 2))
        pts = [
            x1 + r, y1,
            x2 - r, y1,
            x2, y1,
            x2, y1 + r,
            x2, y2 - r,
            x2, y2,
            x2 - r, y2,
            x1 + r, y2,
            x1, y2,
            x1, y2 - r,
            x1, y1 + r,
            x1, y1,
        ]
        return self._canvas.create_polygon(
            pts, smooth=True, fill=fill, outline=outline, width=width
        )

    def _draw_progress_bar(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        current: int,
        maximum: int,
        fill_color: str,
        label_left: str,
        label_right: str,
    ) -> None:
        c = self._canvas
        c.create_text(
            x, y - 10, text=label_left, fill=FG_SECONDARY, anchor="sw", font=("Helvetica Neue", 10, "bold")
        )
        c.create_text(
            x + w, y - 10, text=label_right, fill=FG_PRIMARY, anchor="se", font=("Menlo", 10, "bold")
        )
        self._draw_round_rect(x, y, x + w, y + h, r=h / 2, fill="#090F1D", outline=BORDER, width=1)
        ratio = max(0.0, min(1.0, current / max(1, maximum)))
        if ratio > 0:
            fw = max(h, w * ratio)
            self._draw_round_rect(x + 1, y + 1, x + fw - 1, y + h - 1, r=(h - 2) / 2, fill=fill_color, outline="", width=0)

    def _render_arena_canvas(self) -> None:
        c = self._canvas
        w = max(620, c.winfo_width())
        h = max(320, c.winfo_height())
        c.delete("all")

        snap = self._last_snapshot
        state = str(snap.get("state", STATE_IDLE))
        mode = str(snap.get("mode", "solo"))
        banner = str(snap.get("banner", "LexiSiege Arena"))
        p1 = snap.get("p1") or {}
        p2 = snap.get("p2") or {}

        # Bandeau supérieur
        accent_map = {
            STATE_IDLE: "#38BDF8",
            STATE_SOLO_BOSS: "#A855F7",
            STATE_DUEL_1V1: "#38BDF8",
            STATE_VOCAL_TRAINING: "#34D399",
            STATE_GAME_OVER: "#FACC15",
        }
        accent = accent_map.get(state, "#38BDF8")
        self._draw_round_rect(18, 14, w - 18, 56, r=10, fill="#0F172A", outline=BORDER, width=1)
        c.create_rectangle(18, 22, 23, 48, fill=accent, outline="")
        c.create_text(
            36, 35, text=banner, fill=FG_PRIMARY, anchor="w", font=("Helvetica Neue", 13, "bold")
        )
        c.create_text(
            w - 32,
            35,
            text=state.replace("_", " "),
            fill=accent,
            anchor="e",
            font=("Menlo", 10, "bold"),
        )

        # Vue IDLE
        if state == STATE_IDLE:
            cx, cy = w / 2, h / 2 + 18
            self._draw_round_rect(w * 0.14, 86, w * 0.86, h - 28, r=16, fill="#0F172A", outline=BORDER, width=1.5)
            c.create_text(
                cx, cy - 52, text="LEXISIEGE ARENA", fill=FG_PRIMARY, font=("Helvetica Neue", 24, "bold")
            )
            c.create_text(
                cx,
                cy - 18,
                text="Frappe rapide, duel de châteaux et entraînement oral sur Ingescape v4",
                fill=FG_SECONDARY,
                font=("Helvetica Neue", 12),
            )
            badges = [
                ("⚔  Solo Boss", "#7C3AED", "!solo"),
                ("🏰  1vs1 Châteaux", "#0284C7", "!1v1"),
                ("🎤  Vocal Oral", "#059669", "!vocal"),
            ]
            bw, gap = 165, 18
            start_x = cx - (3 * bw + 2 * gap) / 2
            for idx, (lbl, col, cmd) in enumerate(badges):
                bx = start_x + idx * (bw + gap)
                self._draw_round_rect(bx, cy + 16, bx + bw, cy + 78, r=12, fill="#162036", outline=col, width=1.5)
                c.create_text(bx + bw / 2, cy + 38, text=lbl, fill=FG_PRIMARY, font=("Helvetica Neue", 11, "bold"))
                c.create_text(bx + bw / 2, cy + 60, text=cmd, fill=col, font=("Menlo", 10))
            return

        # Vue SOLO BOSS
        if state == STATE_SOLO_BOSS or (state == STATE_GAME_OVER and mode == "solo"):
            boss_hp = int(snap.get("boss_hp", 0))
            boss_max = max(1, int(snap.get("boss_max_hp", 300)))
            p1_hp = int(p1.get("hp", 100))
            p1_max = max(1, int(p1.get("max_hp", 100)))
            word = str(p1.get("target_word", "")) or "—"
            combo = int(p1.get("combo", 1))
            streak = int(p1.get("streak", 0))

            # Emblème Boss + Barre PV Boss
            bx = w / 2
            c.create_oval(bx - 30, 70, bx + 30, 130, fill="#2E1065", outline="#A855F7", width=3)
            c.create_oval(bx - 18, 82, bx + 18, 118, fill="#7C3AED", outline="#E9D5FF", width=1.5)
            c.create_text(bx, 100, text="☠", fill=FG_PRIMARY, font=("Helvetica Neue", 18, "bold"))

            self._draw_progress_bar(
                64,
                156,
                w - 128,
                18,
                boss_hp,
                boss_max,
                hp_color(boss_hp / boss_max),
                "GARDIEN (BOSS)",
                f"{boss_hp} / {boss_max} PV",
            )

            # Carte mot cible centrale
            card_top = 194
            card_bot = min(h - 74, card_top + 86)
            border_col = THEME["combo"] if combo > 1 else THEME["p1_primary"]
            self._draw_round_rect(64, card_top, w - 64, card_bot, r=14, fill="#0F172A", outline=border_col, width=2)
            c.create_text(
                84,
                card_top + 18,
                text="MOT CIBLE",
                fill=FG_DIM,
                anchor="w",
                font=("Helvetica Neue", 9, "bold"),
            )
            if combo > 1:
                c.create_text(
                    w - 84,
                    card_top + 18,
                    text=f"🔥 COMBO x{combo}  (série {streak})",
                    fill=THEME["combo"],
                    anchor="e",
                    font=("Helvetica Neue", 11, "bold"),
                )
            c.create_text(
                w / 2,
                (card_top + card_bot) / 2 + 8,
                text=word,
                fill=FG_PRIMARY,
                font=("Menlo", 28, "bold"),
            )

            # Barre PV Joueur 1
            self._draw_progress_bar(
                64,
                h - 36,
                w - 128,
                14,
                p1_hp,
                p1_max,
                hp_color(p1_hp / p1_max),
                "JOUEUR 1",
                f"{p1_hp} / {p1_max} PV",
            )
            return

        # Vue 1VS1 CHÂTEAUX
        if state == STATE_DUEL_1V1 or (state == STATE_GAME_OVER and mode == "1v1"):
            mid = w / 2
            panel_w = mid - 58
            for idx, (pdata, title, col, x0) in enumerate(
                [
                    (p1, "CHÂTEAU J1", THEME["p1_primary"], 28.0),
                    (p2, "CHÂTEAU J2", THEME["p2_primary"], mid + 30.0),
                ]
            ):
                hp = int(pdata.get("hp", 250))
                max_hp = max(1, int(pdata.get("max_hp", 250)))
                shield = int(pdata.get("shield", 0))
                word = str(pdata.get("target_word", "")) or "—"
                combo = int(pdata.get("combo", 1))

                self._draw_round_rect(x0, 74, x0 + panel_w, h - 22, r=14, fill="#0F172A", outline=col, width=1.8)
                c.create_text(x0 + 18, 96, text=f"🏰  {title}", fill=col, anchor="w", font=("Helvetica Neue", 13, "bold"))
                if combo > 1:
                    c.create_text(
                        x0 + panel_w - 18, 96, text=f"x{combo}", fill=THEME["combo"], anchor="e", font=("Menlo", 12, "bold")
                    )

                self._draw_progress_bar(
                    x0 + 18,
                    138,
                    panel_w - 36,
                    16,
                    hp,
                    max_hp,
                    hp_color(hp / max_hp),
                    "SANTÉ",
                    f"{hp}/{max_hp} PV",
                )
                self._draw_progress_bar(
                    x0 + 18,
                    184,
                    panel_w - 36,
                    10,
                    shield,
                    60,
                    THEME["shield"],
                    "BOUCLIER",
                    f"+{shield}",
                )

                self._draw_round_rect(
                    x0 + 18, 214, x0 + panel_w - 18, h - 42, r=10, fill="#162036", outline=BORDER, width=1
                )
                c.create_text(
                    x0 + panel_w / 2,
                    (214 + h - 42) / 2,
                    text=word,
                    fill=FG_PRIMARY,
                    font=("Menlo", 22, "bold"),
                )

            # Badge VS central
            c.create_oval(mid - 20, h / 2 - 20, mid + 20, h / 2 + 20, fill="#1E293B", outline="#FACC15", width=2)
            c.create_text(mid, h / 2, text="VS", fill="#FACC15", font=("Helvetica Neue", 12, "bold"))
            return

        # Vue VOCAL
        words_ok = int(p1.get("words_ok", 0))
        goal = max(1, int(snap.get("vocal_goal", 15)))
        avg_conf = float(snap.get("vocal_avg_confidence", 0.0))
        word = str(p1.get("target_word", "")) or "—"

        self._draw_progress_bar(
            64,
            106,
            w - 128,
            20,
            words_ok,
            goal,
            "#10B981",
            "PROGRESSION ORALE",
            f"{words_ok} / {goal} mots  •  Clarté {avg_conf:.0f}%",
        )
        self._draw_round_rect(64, 152, w - 64, h - 36, r=16, fill="#0F172A", outline="#34D399", width=2)
        c.create_text(w / 2, 182, text="PRONONCEZ LE MOT SUIVANT", fill="#34D399", font=("Helvetica Neue", 10, "bold"))
        c.create_text(w / 2, (182 + h - 36) / 2 + 6, text=word, fill=FG_PRIMARY, font=("Menlo", 32, "bold"))

    def _append_log(self, msg: str) -> None:
        self._log_list.insert(tk.END, f"› {msg}")
        if self._log_list.size() > 150:
            self._log_list.delete(0)
        self._log_list.see(tk.END)

    def _on_close(self) -> None:
        try:
            self.platform.stop()
        finally:
            self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Application macOS LexiSiege (Ingescape v4)")
    parser.add_argument("--client-p2", action="store_true", help="Démarre en mode Client J2 (LAN)")
    parser.add_argument("--device", default=None, help="Interface réseau Ingescape (ex: en0)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Port de découverte UDP")
    args = parser.parse_args(argv)

    app = LexiSiegeMacApp(
        start_as_p2=args.client_p2,
        preferred_device=args.device,
        preferred_port=args.port,
    )
    app.run()


if __name__ == "__main__":
    main()
