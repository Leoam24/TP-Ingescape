"""Machine à états et règles métier pures de LexiSiege (testables hors-ligne)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from src.common.config import (
    BOSS_COUNTER_DAMAGE,
    COMBO_TIERS,
    DEFAULT_BASE_DAMAGE,
    DEFAULT_BOSS_MAX_HP,
    DEFAULT_CASTLE_MAX_HP,
    DEFAULT_PLAYER_MAX_HP,
    DIFFICULTIES,
    MAX_SHIELD,
    MODE_TO_STATE,
    SHIELD_GAIN,
    SHIELD_STREAK_STEP,
    STATE_DUEL_1V1,
    STATE_GAME_OVER,
    STATE_IDLE,
    STATE_SOLO_BOSS,
    STATE_VOCAL_TRAINING,
    THEME,
    VOCAL_MIN_CONFIDENCE,
    VOCAL_TARGET_WORDS,
)
from src.word_bank.words import WordSelector, normalize_word


def compute_combo_multiplier(streak: int) -> int:
    """Retourne le multiplicateur de combo correspondant à la série courante."""
    for threshold, multiplier in COMBO_TIERS:
        if streak >= threshold:
            return multiplier
    return 1


def parse_word_payload(raw: str) -> Tuple[str, int]:
    """Extrait `(mot, elapsed_ms)` depuis `'mot|1250'` ou `'mot'`."""
    text = raw.strip()
    if "|" not in text:
        return text, 1500
    word_part, ms_part = text.split("|", 1)
    try:
        elapsed = max(100, int(ms_part.strip()))
    except ValueError:
        elapsed = 1500
    return word_part.strip(), elapsed


def parse_vocal_payload(raw: str) -> Tuple[str, float, int]:
    """Extrait `(mot, confidence, latency_ms)` depuis `'mot|0.92|850'`."""
    parts = [p.strip() for p in raw.split("|")]
    word = parts[0] if parts else ""
    try:
        conf = float(parts[1]) if len(parts) > 1 else 1.0
    except ValueError:
        conf = 1.0
    try:
        latency = max(100, int(parts[2])) if len(parts) > 2 else 1200
    except ValueError:
        latency = 1200
    return word, max(0.0, min(1.0, conf)), latency


def parse_chat_command(message: str) -> Optional[Tuple[str, str]]:
    """Parse une commande chat Whiteboard (`!solo`, `!1v1`, `!vocal`, `!stop`)."""
    stripped = message.strip()
    # Ignore les messages émis par l'arbitre ou préfixés Whiteboard "Name: ..."
    if ":" in stripped and not stripped.startswith("!"):
        _, maybe_cmd = stripped.split(":", 1)
        stripped = maybe_cmd.strip()
    if not stripped.startswith("!"):
        return None
    tokens = stripped[1:].lower().split()
    if not tokens:
        return None
    cmd = tokens[0]
    diff = tokens[1] if len(tokens) > 1 and tokens[1] in DIFFICULTIES else "medium"
    if cmd in ("solo", "1v1", "1vs1", "vocal", "stop", "reset", "help"):
        normalized = "1v1" if cmd == "1vs1" else cmd
        return normalized, diff
    return None


@dataclass
class PlayerStats:
    """État et statistiques temps réel d'un joueur."""

    player_id: str
    hp: int
    max_hp: int
    shield: int = 0
    streak: int = 0
    best_streak: int = 0
    words_ok: int = 0
    errors: int = 0
    chars_typed: int = 0
    total_time_ms: int = 0
    target_word: str = ""
    word_weight: int = 1
    confidence_sum: float = 0.0
    last_feedback: str = ""

    @property
    def wpm(self) -> float:
        """Mots par minute estimés (base standard 5 caractères = 1 mot)."""
        if self.total_time_ms <= 0 or self.chars_typed <= 0:
            return 0.0
        minutes = self.total_time_ms / 60000.0
        return round((self.chars_typed / 5.0) / minutes, 1)

    @property
    def accuracy(self) -> float:
        """Pourcentage de mots validés sans erreur."""
        total = self.words_ok + self.errors
        return 100.0 if total == 0 else round((self.words_ok / total) * 100.0, 1)

    def to_dict(self) -> Dict[str, object]:
        return {
            "id": self.player_id,
            "hp": self.hp,
            "max_hp": self.max_hp,
            "shield": self.shield,
            "streak": self.streak,
            "combo": compute_combo_multiplier(self.streak),
            "best_streak": self.best_streak,
            "words_ok": self.words_ok,
            "errors": self.errors,
            "wpm": self.wpm,
            "accuracy": self.accuracy,
            "target_word": self.target_word,
            "last_feedback": self.last_feedback,
        }


@dataclass
class GameTurnResult:
    """Résultat d'une action de jeu pour mise à jour des sorties Ingescape."""

    accepted: bool
    chat_announcement: Optional[str] = None
    request_next_for: List[str] = field(default_factory=list)
    victory: bool = False


class GameEngineLogic:
    """Cœur déterministe des modes Solo Boss, 1vs1 Châteaux et Mode Vocal."""

    def __init__(
        self,
        base_damage: int = DEFAULT_BASE_DAMAGE,
        fallback_selector: Optional[WordSelector] = None,
    ) -> None:
        self.base_damage = base_damage
        self._fallback_selector = fallback_selector or WordSelector()
        self.state = STATE_IDLE
        self.mode = "solo"
        self.difficulty = "medium"
        self.winner: Optional[str] = None
        self.status_banner = "En attente — tapez !solo, !1v1 ou !vocal dans le chat"
        self.boss_hp = DEFAULT_BOSS_MAX_HP
        self.boss_max_hp = DEFAULT_BOSS_MAX_HP
        self.vocal_goal = VOCAL_TARGET_WORDS
        self.players: Dict[str, PlayerStats] = {
            "P1": PlayerStats("P1", DEFAULT_PLAYER_MAX_HP, DEFAULT_PLAYER_MAX_HP),
            "P2": PlayerStats("P2", DEFAULT_CASTLE_MAX_HP, DEFAULT_CASTLE_MAX_HP),
        }

    def start_game(self, mode: str, difficulty: str = "medium") -> GameTurnResult:
        """Initialise une nouvelle partie dans le mode demandé."""
        norm_mode = "1v1" if mode == "1vs1" else mode.lower().strip()
        if norm_mode not in MODE_TO_STATE:
            return GameTurnResult(False, f"Mode inconnu '{mode}'. Utilisez solo, 1v1 ou vocal.")

        self.mode = norm_mode
        self.difficulty = difficulty if difficulty in DIFFICULTIES else "medium"
        self.state = MODE_TO_STATE[norm_mode]
        self.winner = None

        if norm_mode == "solo":
            self.boss_max_hp = DEFAULT_BOSS_MAX_HP
            self.boss_hp = DEFAULT_BOSS_MAX_HP
            self.players["P1"] = PlayerStats("P1", DEFAULT_PLAYER_MAX_HP, DEFAULT_PLAYER_MAX_HP)
            self.status_banner = f"SOLO BOSS ({self.difficulty.upper()}) — Terrasser le Gardien !"
            needed = ["P1"]
            msg = f"Combat de Boss démarré ({self.difficulty}) ! Frappez vite et sans faute."
        elif norm_mode == "1v1":
            self.players["P1"] = PlayerStats("P1", DEFAULT_CASTLE_MAX_HP, DEFAULT_CASTLE_MAX_HP)
            self.players["P2"] = PlayerStats("P2", DEFAULT_CASTLE_MAX_HP, DEFAULT_CASTLE_MAX_HP)
            self.status_banner = f"DUEL 1VS1 ({self.difficulty.upper()}) — Détruisez le château ennemi !"
            needed = ["P1", "P2"]
            msg = f"Bataille de Châteaux lancée ({self.difficulty}) ! Joueur 1 vs Joueur 2."
        else:
            self.players["P1"] = PlayerStats("P1", DEFAULT_PLAYER_MAX_HP, DEFAULT_PLAYER_MAX_HP)
            self.status_banner = f"MODE VOCAL ({self.difficulty.upper()}) — Prononcez {self.vocal_goal} mots !"
            needed = ["P1"]
            msg = f"Entraînement Vocal lancé ({self.difficulty}) — objectif {self.vocal_goal} mots."

        for pid in needed:
            word, weight = self._fallback_selector.pick_word(self.difficulty, player_id=pid)
            self.players[pid].target_word = word
            self.players[pid].word_weight = weight

        return GameTurnResult(True, chat_announcement=msg, request_next_for=needed)

    def stop_game(self) -> GameTurnResult:
        """Interrompt la partie en cours."""
        self.state = STATE_IDLE
        self.winner = None
        self.status_banner = "Partie arrêtée — tapez !solo, !1v1 ou !vocal pour rejouer"
        return GameTurnResult(True, chat_announcement="Partie interrompue.")

    def assign_word(self, player_id: str, word: str, weight: int) -> None:
        """Met à jour le mot cible attribué par WordBank."""
        if player_id in self.players and word:
            self.players[player_id].target_word = word
            self.players[player_id].word_weight = max(1, weight)

    def submit_typing(self, player_id: str, typed_word: str, elapsed_ms: int = 1500) -> GameTurnResult:
        """Traite une tentative clavier en mode Solo Boss ou Duel 1vs1."""
        if self.state not in (STATE_SOLO_BOSS, STATE_DUEL_1V1):
            return GameTurnResult(False)
        if player_id not in self.players or not typed_word.strip():
            return GameTurnResult(False)

        player = self.players[player_id]
        target = player.target_word
        if not target:
            return GameTurnResult(False)

        is_exact = typed_word.strip() == target
        if not is_exact:
            return self._handle_typing_error(player, typed_word)

        player.streak += 1
        player.best_streak = max(player.best_streak, player.streak)
        player.words_ok += 1
        player.chars_typed += len(target)
        player.total_time_ms += max(100, elapsed_ms)

        combo = compute_combo_multiplier(player.streak)
        damage = self.base_damage * combo + player.word_weight

        if self.state == STATE_SOLO_BOSS:
            return self._apply_solo_hit(player, damage, combo)
        return self._apply_duel_hit(player, damage, combo)

    def _handle_typing_error(self, player: PlayerStats, typed_word: str) -> GameTurnResult:
        player.streak = 0
        player.errors += 1
        player.last_feedback = f"Erreur ('{typed_word.strip()}')"

        if self.state == STATE_SOLO_BOSS:
            player.hp = max(0, player.hp - BOSS_COUNTER_DAMAGE)
            if player.hp == 0:
                self.state = STATE_GAME_OVER
                self.winner = "BOSS"
                self.status_banner = "DÉFAITE — Le Boss a submergé vos défenses !"
                return GameTurnResult(True, "Défaite ! Le Boss remporte le combat.", victory=True)
            return GameTurnResult(
                True,
                f"Faute de frappe ! Combo brisé — le Boss contre-attaque (-{BOSS_COUNTER_DAMAGE} PV).",
            )

        return GameTurnResult(True, f"{player.player_id} rate son mot : combo réinitialisé !")

    def _apply_solo_hit(self, player: PlayerStats, damage: int, combo: int) -> GameTurnResult:
        self.boss_hp = max(0, self.boss_hp - damage)
        player.last_feedback = f"-{damage} PV (x{combo})"

        if self.boss_hp == 0:
            self.state = STATE_GAME_OVER
            self.winner = "P1"
            self.status_banner = f"VICTOIRE ! Boss vaincu ({player.wpm} WPM, {player.accuracy}%)"
            return GameTurnResult(
                True,
                f"VICTOIRE ! Boss éliminé en {player.words_ok} mots ({player.wpm} WPM) !",
                victory=True,
            )

        next_word, weight = self._fallback_selector.pick_word(self.difficulty, player_id="P1")
        player.target_word = next_word
        player.word_weight = weight
        combo_note = f" COMBO x{combo} !" if combo > 1 else ""
        return GameTurnResult(
            True,
            f"Coup critique -{damage} PV !{combo_note} (Boss: {self.boss_hp}/{self.boss_max_hp})",
            request_next_for=["P1"],
        )

    def _apply_duel_hit(self, attacker: PlayerStats, damage: int, combo: int) -> GameTurnResult:
        defender_id = "P2" if attacker.player_id == "P1" else "P1"
        defender = self.players[defender_id]

        absorbed = min(defender.shield, damage)
        defender.shield -= absorbed
        hp_damage = damage - absorbed
        defender.hp = max(0, defender.hp - hp_damage)

        shield_msg = ""
        if attacker.streak > 0 and attacker.streak % SHIELD_STREAK_STEP == 0:
            attacker.shield = min(MAX_SHIELD, attacker.shield + SHIELD_GAIN)
            shield_msg = f" +Bouclier ({attacker.shield})"

        attacker.last_feedback = f"-{damage} ({combo}x){shield_msg}"

        if defender.hp == 0:
            self.state = STATE_GAME_OVER
            self.winner = attacker.player_id
            self.status_banner = (
                f"VICTOIRE {attacker.player_id} ! Château {defender_id} détruit ({attacker.wpm} WPM)"
            )
            return GameTurnResult(
                True,
                f"FIN DU DUEL ! {attacker.player_id} détruit le château {defender_id} ({attacker.wpm} WPM) !",
                victory=True,
            )

        next_word, weight = self._fallback_selector.pick_word(
            self.difficulty, player_id=attacker.player_id
        )
        attacker.target_word = next_word
        attacker.word_weight = weight
        return GameTurnResult(
            True,
            f"{attacker.player_id} inflige {damage} dégâts à {defender_id} (x{combo}){shield_msg}.",
            request_next_for=[attacker.player_id],
        )

    def submit_vocal(
        self, spoken_word: str, confidence: float = 1.0, latency_ms: int = 1200
    ) -> GameTurnResult:
        """Traite une reconnaissance vocale en Mode Vocal."""
        if self.state != STATE_VOCAL_TRAINING:
            return GameTurnResult(False)
        player = self.players["P1"]
        if not spoken_word.strip() or not player.target_word:
            return GameTurnResult(False)

        if confidence < VOCAL_MIN_CONFIDENCE:
            player.errors += 1
            player.streak = 0
            player.last_feedback = f"Articulation faible ({int(confidence * 100)}%)"
            return GameTurnResult(True, "Prononciation trop floue — répétez clairement.")

        if normalize_word(spoken_word) != normalize_word(player.target_word):
            player.errors += 1
            player.streak = 0
            player.last_feedback = f"Entendu '{spoken_word.strip()}'"
            return GameTurnResult(True, f"Mot entendu '{spoken_word.strip()}' ≠ '{player.target_word}'.")

        player.streak += 1
        player.best_streak = max(player.best_streak, player.streak)
        player.words_ok += 1
        player.chars_typed += len(player.target_word)
        player.total_time_ms += max(100, latency_ms)
        player.confidence_sum += confidence
        avg_conf = round((player.confidence_sum / player.words_ok) * 100.0, 1)
        player.last_feedback = f"OK ({int(confidence * 100)}%)"

        if player.words_ok >= self.vocal_goal:
            self.state = STATE_GAME_OVER
            self.winner = "P1"
            self.status_banner = (
                f"ENTRAÎNEMENT TERMINÉ ! {player.wpm} WPM | Clarté moy. {avg_conf}%"
            )
            return GameTurnResult(
                True,
                f"Bravo ! {self.vocal_goal} mots prononcés ({player.wpm} WPM, clarté {avg_conf}%).",
                victory=True,
            )

        next_word, weight = self._fallback_selector.pick_word(self.difficulty, player_id="P1")
        player.target_word = next_word
        player.word_weight = weight
        return GameTurnResult(
            True,
            f"Parfait ({player.words_ok}/{self.vocal_goal}) — clarté {int(confidence * 100)}% !",
            request_next_for=["P1"],
        )

    def preferred_bg_color(self) -> str:
        """Couleur de fond Whiteboard associée à l'état courant."""
        return {
            STATE_IDLE: THEME["bg_idle"],
            STATE_SOLO_BOSS: THEME["bg_solo"],
            STATE_DUEL_1V1: THEME["bg_1v1"],
            STATE_VOCAL_TRAINING: THEME["bg_vocal"],
            STATE_GAME_OVER: THEME["bg_gameover"],
        }.get(self.state, THEME["bg_idle"])

    def to_hud_snapshot(self) -> Dict[str, object]:
        """Sérialise l'état courant pour WhiteboardRenderer."""
        p1 = self.players["P1"]
        avg_conf = (
            round((p1.confidence_sum / p1.words_ok) * 100.0, 1)
            if p1.words_ok > 0 and p1.confidence_sum > 0
            else 0.0
        )
        return {
            "state": self.state,
            "mode": self.mode,
            "difficulty": self.difficulty,
            "winner": self.winner,
            "banner": self.status_banner,
            "boss_hp": self.boss_hp,
            "boss_max_hp": self.boss_max_hp,
            "vocal_goal": self.vocal_goal,
            "vocal_avg_confidence": avg_conf,
            "p1": p1.to_dict(),
            "p2": self.players["P2"].to_dict(),
        }
