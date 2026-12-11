"""Calcul de scène et diff incrémental pour le Whiteboard Ingescape."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Tuple

from src.common.config import (
    STATE_DUEL_1V1,
    STATE_GAME_OVER,
    STATE_IDLE,
    STATE_SOLO_BOSS,
    STATE_VOCAL_TRAINING,
    THEME,
)


@dataclass(frozen=True)
class SceneElementSpec:
    """Description déclarative d'un élément graphique du Whiteboard."""

    key: str
    kind: str  # "shape" | "text"
    props: Dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class RenderCommand:
    """Opération atomique à exécuter sur les services du Whiteboard."""

    op: str  # "addShape" | "addText" | "setStringProperty" | "setDoubleProperty" | "moveTo" | "remove"
    key: str
    args: Tuple[object, ...]


def hp_color(ratio: float) -> str:
    """Retourne la couleur de barre de vie en fonction du ratio [0..1]."""
    if ratio > 0.55:
        return THEME["hp_good"]
    if ratio > 0.25:
        return THEME["hp_warn"]
    return THEME["hp_low"]


def _bar_width(current: int, maximum: int, full_width: float) -> float:
    if maximum <= 0:
        return 0.0
    ratio = max(0.0, min(1.0, current / maximum))
    return round(max(2.0 if current > 0 else 0.0, full_width * ratio), 1)


def build_scene_layout(
    snapshot: Dict[str, object], width: int = 800, height: int = 600
) -> List[SceneElementSpec]:
    """Construit la scène cible complète à partir d'un `hud_snapshot_json`."""
    w = max(560, int(width or 800))
    h = max(420, int(height or 600))
    state = str(snapshot.get("state", STATE_IDLE))
    banner = str(snapshot.get("banner", "LexiSiege Arena"))
    p1 = snapshot.get("p1") or {}
    p2 = snapshot.get("p2") or {}

    elements: List[SceneElementSpec] = [
        SceneElementSpec(
            "banner_bg",
            "shape",
            {
                "shape": "rectangle",
                "x": 20.0,
                "y": 16.0,
                "width": float(w - 40),
                "height": 52.0,
                "fill": THEME["panel_bg"],
                "stroke": THEME["panel_border"],
                "strokeWidth": 2.0,
            },
        ),
        SceneElementSpec(
            "banner_text",
            "text",
            {"text": banner, "x": 36.0, "y": 30.0, "color": THEME["text_primary"]},
        ),
    ]

    if state == STATE_IDLE:
        elements.extend(
            [
                SceneElementSpec(
                    "idle_card",
                    "shape",
                    {
                        "shape": "rectangle",
                        "x": 60.0,
                        "y": 120.0,
                        "width": float(w - 120),
                        "height": 190.0,
                        "fill": THEME["panel_bg"],
                        "stroke": THEME["p1_primary"],
                        "strokeWidth": 2.0,
                    },
                ),
                SceneElementSpec(
                    "idle_title",
                    "text",
                    {
                        "text": "LEXISIEGE ARENA — Choisissez un mode",
                        "x": 90.0,
                        "y": 150.0,
                        "color": THEME["combo"],
                    },
                ),
                SceneElementSpec(
                    "idle_help",
                    "text",
                    {
                        "text": "Chat : !solo | !1v1 | !vocal (ou easy / medium / hard)",
                        "x": 90.0,
                        "y": 205.0,
                        "color": THEME["text_primary"],
                    },
                ),
            ]
        )
        return elements

    if state in (STATE_SOLO_BOSS, STATE_VOCAL_TRAINING) or (
        state == STATE_GAME_OVER and snapshot.get("mode") in ("solo", "vocal")
    ):
        boss_hp = int(snapshot.get("boss_hp", 0))
        boss_max = max(1, int(snapshot.get("boss_max_hp", 300)))
        bar_w = float(w - 160)
        ratio = boss_hp / boss_max

        if snapshot.get("mode") == "solo":
            elements.extend(
                [
                    SceneElementSpec(
                        "boss_avatar",
                        "shape",
                        {
                            "shape": "ellipse",
                            "x": float(w / 2 - 42),
                            "y": 92.0,
                            "width": 84.0,
                            "height": 84.0,
                            "fill": THEME["boss_primary"],
                            "stroke": THEME["text_primary"],
                            "strokeWidth": 3.0,
                        },
                    ),
                    SceneElementSpec(
                        "boss_hp_bg",
                        "shape",
                        {
                            "shape": "rectangle",
                            "x": 80.0,
                            "y": 192.0,
                            "width": bar_w,
                            "height": 26.0,
                            "fill": "#0F172A",
                            "stroke": THEME["panel_border"],
                            "strokeWidth": 2.0,
                        },
                    ),
                    SceneElementSpec(
                        "boss_hp_fill",
                        "shape",
                        {
                            "shape": "rectangle",
                            "x": 80.0,
                            "y": 192.0,
                            "width": _bar_width(boss_hp, boss_max, bar_w),
                            "height": 26.0,
                            "fill": hp_color(ratio),
                            "stroke": "transparent",
                            "strokeWidth": 0.0,
                        },
                    ),
                    SceneElementSpec(
                        "boss_hp_label",
                        "text",
                        {
                            "text": f"BOSS : {boss_hp} / {boss_max} PV",
                            "x": 90.0,
                            "y": 226.0,
                            "color": THEME["text_primary"],
                        },
                    ),
                ]
            )
        else:
            words_ok = int(p1.get("words_ok", 0))
            goal = max(1, int(snapshot.get("vocal_goal", 15)))
            avg_conf = float(snapshot.get("vocal_avg_confidence", 0.0))
            elements.extend(
                [
                    SceneElementSpec(
                        "vocal_bg",
                        "shape",
                        {
                            "shape": "rectangle",
                            "x": 80.0,
                            "y": 140.0,
                            "width": bar_w,
                            "height": 30.0,
                            "fill": "#0F172A",
                            "stroke": THEME["panel_border"],
                            "strokeWidth": 2.0,
                        },
                    ),
                    SceneElementSpec(
                        "vocal_fill",
                        "shape",
                        {
                            "shape": "rectangle",
                            "x": 80.0,
                            "y": 140.0,
                            "width": _bar_width(words_ok, goal, bar_w),
                            "height": 30.0,
                            "fill": THEME["hp_good"],
                            "stroke": "transparent",
                            "strokeWidth": 0.0,
                        },
                    ),
                    SceneElementSpec(
                        "vocal_label",
                        "text",
                        {
                            "text": f"PROGRESSION ORALE : {words_ok}/{goal} mots | Clarté {avg_conf}%",
                            "x": 80.0,
                            "y": 182.0,
                            "color": THEME["text_primary"],
                        },
                    ),
                ]
            )

        p1_hp = int(p1.get("hp", 100))
        p1_max = max(1, int(p1.get("max_hp", 100)))
        word = str(p1.get("target_word", "")) or "—"
        combo = int(p1.get("combo", 1))
        streak = int(p1.get("streak", 0))
        wpm = p1.get("wpm", 0.0)
        acc = p1.get("accuracy", 100.0)

        elements.extend(
            [
                SceneElementSpec(
                    "word_card",
                    "shape",
                    {
                        "shape": "rectangle",
                        "x": 80.0,
                        "y": float(h - 270),
                        "width": float(w - 160),
                        "height": 96.0,
                        "fill": THEME["panel_bg"],
                        "stroke": THEME["combo"] if combo > 1 else THEME["p1_primary"],
                        "strokeWidth": 3.0,
                    },
                ),
                SceneElementSpec(
                    "word_text",
                    "text",
                    {
                        "text": f"MOT CIBLE : {word}",
                        "x": 110.0,
                        "y": float(h - 235),
                        "color": THEME["text_primary"],
                    },
                ),
                SceneElementSpec(
                    "combo_text",
                    "text",
                    {
                        "text": f"COMBO x{combo} (série {streak})",
                        "x": 80.0,
                        "y": float(h - 150),
                        "color": THEME["combo"],
                    },
                ),
                SceneElementSpec(
                    "stats_text",
                    "text",
                    {
                        "text": f"Joueur : {p1_hp}/{p1_max} PV | {wpm} WPM | Précision {acc}%",
                        "x": 80.0,
                        "y": float(h - 110),
                        "color": THEME["text_muted"],
                    },
                ),
            ]
        )
        return elements

    # Mode 1vs1 (Bataille de Châteaux)
    half_w = float((w - 120) / 2)
    p1_hp = int(p1.get("hp", 250))
    p1_max = max(1, int(p1.get("max_hp", 250)))
    p2_hp = int(p2.get("hp", 250))
    p2_max = max(1, int(p2.get("max_hp", 250)))
    p2_x = float(w / 2 + 20)

    elements.extend(
        [
            SceneElementSpec(
                "p1_castle",
                "shape",
                {
                    "shape": "rectangle",
                    "x": 40.0,
                    "y": 100.0,
                    "width": half_w,
                    "height": 170.0,
                    "fill": THEME["panel_bg"],
                    "stroke": THEME["p1_primary"],
                    "strokeWidth": 3.0,
                },
            ),
            SceneElementSpec(
                "p1_title",
                "text",
                {
                    "text": f"CHÂTEAU J1 : {p1_hp}/{p1_max} PV (Bouclier {p1.get('shield', 0)})",
                    "x": 56.0,
                    "y": 118.0,
                    "color": THEME["p1_primary"],
                },
            ),
            SceneElementSpec(
                "p1_hp_bg",
                "shape",
                {
                    "shape": "rectangle",
                    "x": 56.0,
                    "y": 152.0,
                    "width": half_w - 32.0,
                    "height": 22.0,
                    "fill": "#0F172A",
                    "stroke": THEME["panel_border"],
                    "strokeWidth": 1.0,
                },
            ),
            SceneElementSpec(
                "p1_hp_fill",
                "shape",
                {
                    "shape": "rectangle",
                    "x": 56.0,
                    "y": 152.0,
                    "width": _bar_width(p1_hp, p1_max, half_w - 32.0),
                    "height": 22.0,
                    "fill": hp_color(p1_hp / p1_max),
                    "stroke": "transparent",
                    "strokeWidth": 0.0,
                },
            ),
            SceneElementSpec(
                "p1_word",
                "text",
                {
                    "text": f"Mot J1 : {p1.get('target_word', '—')}",
                    "x": 56.0,
                    "y": 195.0,
                    "color": THEME["text_primary"],
                },
            ),
            SceneElementSpec(
                "p1_stats",
                "text",
                {
                    "text": f"{p1.get('wpm', 0)} WPM | x{p1.get('combo', 1)}",
                    "x": 56.0,
                    "y": 230.0,
                    "color": THEME["text_muted"],
                },
            ),
            SceneElementSpec(
                "p2_castle",
                "shape",
                {
                    "shape": "rectangle",
                    "x": p2_x,
                    "y": 100.0,
                    "width": half_w,
                    "height": 170.0,
                    "fill": THEME["panel_bg"],
                    "stroke": THEME["p2_primary"],
                    "strokeWidth": 3.0,
                },
            ),
            SceneElementSpec(
                "p2_title",
                "text",
                {
                    "text": f"CHÂTEAU J2 : {p2_hp}/{p2_max} PV (Bouclier {p2.get('shield', 0)})",
                    "x": p2_x + 16.0,
                    "y": 118.0,
                    "color": THEME["p2_primary"],
                },
            ),
            SceneElementSpec(
                "p2_hp_bg",
                "shape",
                {
                    "shape": "rectangle",
                    "x": p2_x + 16.0,
                    "y": 152.0,
                    "width": half_w - 32.0,
                    "height": 22.0,
                    "fill": "#0F172A",
                    "stroke": THEME["panel_border"],
                    "strokeWidth": 1.0,
                },
            ),
            SceneElementSpec(
                "p2_hp_fill",
                "shape",
                {
                    "shape": "rectangle",
                    "x": p2_x + 16.0,
                    "y": 152.0,
                    "width": _bar_width(p2_hp, p2_max, half_w - 32.0),
                    "height": 22.0,
                    "fill": hp_color(p2_hp / p2_max),
                    "stroke": "transparent",
                    "strokeWidth": 0.0,
                },
            ),
            SceneElementSpec(
                "p2_word",
                "text",
                {
                    "text": f"Mot J2 : {p2.get('target_word', '—')}",
                    "x": p2_x + 16.0,
                    "y": 195.0,
                    "color": THEME["text_primary"],
                },
            ),
            SceneElementSpec(
                "p2_stats",
                "text",
                {
                    "text": f"{p2.get('wpm', 0)} WPM | x{p2.get('combo', 1)}",
                    "x": p2_x + 16.0,
                    "y": 230.0,
                    "color": THEME["text_muted"],
                },
            ),
        ]
    )
    return elements


class WhiteboardSceneDiff:
    """Calcule le diff incrémental entre la scène actuelle et la scène cible."""

    STRING_PROPS = ("text", "color", "fill", "stroke")
    DOUBLE_PROPS = ("width", "height", "strokeWidth")

    def __init__(self) -> None:
        self._current: Dict[str, SceneElementSpec] = {}

    def reset(self) -> None:
        self._current.clear()

    def diff(self, desired: List[SceneElementSpec]) -> List[RenderCommand]:
        """Retourne les commandes minimales pour passer de l'état courant à `desired`."""
        commands: List[RenderCommand] = []
        desired_map = {item.key: item for item in desired}

        # 1. Supprimer les éléments disparus ou dont le type a changé
        for key in list(self._current.keys()):
            if key not in desired_map or self._current[key].kind != desired_map[key].kind:
                commands.append(RenderCommand("remove", key, ()))
                del self._current[key]

        # 2. Créer ou mettre à jour les éléments cibles
        for spec in desired:
            prev = self._current.get(spec.key)
            if prev is None:
                if spec.kind == "shape":
                    p = spec.props
                    commands.append(
                        RenderCommand(
                            "addShape",
                            spec.key,
                            (
                                p["shape"],
                                float(p["x"]),
                                float(p["y"]),
                                float(p["width"]),
                                float(p["height"]),
                                str(p["fill"]),
                                str(p["stroke"]),
                                float(p["strokeWidth"]),
                            ),
                        )
                    )
                else:
                    p = spec.props
                    commands.append(
                        RenderCommand(
                            "addText",
                            spec.key,
                            (str(p["text"]), float(p["x"]), float(p["y"]), str(p["color"])),
                        )
                    )
                self._current[spec.key] = spec
                continue

            # Diff de position
            if (
                prev.props.get("x") != spec.props.get("x")
                or prev.props.get("y") != spec.props.get("y")
            ):
                commands.append(
                    RenderCommand(
                        "moveTo",
                        spec.key,
                        (float(spec.props["x"]), float(spec.props["y"])),
                    )
                )

            # Diff de propriétés texte/couleur
            for prop in self.STRING_PROPS:
                if prop in spec.props and prev.props.get(prop) != spec.props[prop]:
                    commands.append(
                        RenderCommand(
                            "setStringProperty", spec.key, (prop, str(spec.props[prop]))
                        )
                    )

            # Diff de propriétés numériques
            for prop in self.DOUBLE_PROPS:
                if prop in spec.props and prev.props.get(prop) != spec.props[prop]:
                    commands.append(
                        RenderCommand(
                            "setDoubleProperty", spec.key, (prop, float(spec.props[prop]))
                        )
                    )

            self._current[spec.key] = spec

        return commands
