"""Constantes globales de réseau, équilibrage de jeu et thème Whiteboard."""

DEFAULT_PORT = 5670

# États et modes de jeu
STATE_IDLE = "IDLE"
STATE_SOLO_BOSS = "SOLO_BOSS"
STATE_DUEL_1V1 = "DUEL_1V1"
STATE_VOCAL_TRAINING = "VOCAL_TRAINING"
STATE_GAME_OVER = "GAME_OVER"

MODE_TO_STATE = {
    "solo": STATE_SOLO_BOSS,
    "1v1": STATE_DUEL_1V1,
    "vocal": STATE_VOCAL_TRAINING,
}

DIFFICULTIES = ("easy", "medium", "hard")

# Paramètres d'équilibrage
DEFAULT_BOSS_MAX_HP = 300
DEFAULT_PLAYER_MAX_HP = 100
DEFAULT_CASTLE_MAX_HP = 250
DEFAULT_BASE_DAMAGE = 15
BOSS_COUNTER_DAMAGE = 12
VOCAL_TARGET_WORDS = 15
VOCAL_MIN_CONFIDENCE = 0.50

# Paliers de combo (seuil_streak, multiplicateur)
COMBO_TIERS = (
    (10, 4),
    (5, 3),
    (3, 2),
)

# Bouclier 1vs1
SHIELD_STREAK_STEP = 3
SHIELD_GAIN = 15
MAX_SHIELD = 60

# Palette graphique Whiteboard
THEME = {
    "bg_idle": "#EEF2F7",
    "bg_solo": "#F3EFFA",
    "bg_1v1": "#EFF6FF",
    "bg_vocal": "#ECFDF5",
    "bg_gameover": "#E2E8F0",
    "panel_bg": "#1E293B",
    "panel_border": "#334155",
    "text_primary": "#F8FAFC",
    "text_muted": "#94A3B8",
    "p1_primary": "#38BDF8",
    "p2_primary": "#F87171",
    "boss_primary": "#A855F7",
    "hp_good": "#22C55E",
    "hp_warn": "#F59E0B",
    "hp_low": "#EF4444",
    "shield": "#60A5FA",
    "combo": "#FACC15",
}
