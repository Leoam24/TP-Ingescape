"""Gestion du lexique et tirage adaptatif sans répétition immédiate."""

from __future__ import annotations

import random
import unicodedata
from typing import Dict, List, Optional, Tuple

from src.common.config import DIFFICULTIES

WORD_POOLS: Dict[str, Tuple[str, ...]] = {
    "easy": (
        "arc", "roi", "tour", "mur", "feu", "lame", "fort", "clef",
        "pont", "bouc", "duc", "or", "fer", "vent", "roc", "nuit",
        "jour", "sort", "mage", "pas", "cri", "voie", "coup", "choc",
    ),
    "medium": (
        "chateau", "rempart", "bouclier", "chevalier", "catapulte", "forgeron",
        "dragon", "donjon", "bataille", "victoire", "bastion", "arbalete",
        "gardien", "couronne", "paladin", "citadelle", "etendard", "strategie",
        "reflexe", "clavier", "cadence", "precision", "eloquence", "flamme",
    ),
    "hard": (
        "fortification", "architecture", "synchronisation", "interoperabilite",
        "concatenation", "decentralise", "incandescence", "invulnerabilite",
        "orchestrateur", "imperturbable", "transcendance", "conflagration",
        "imperissable", "articulation", "prononciation", "fluidification",
        "pulverisation", "magnificence", "irreprochable", "constellation",
    ),
}

DIFFICULTY_WEIGHT_BONUS = {
    "easy": 0,
    "medium": 3,
    "hard": 7,
}


def normalize_word(text: str) -> str:
    """Normalise un mot (minuscules, sans accents ni espaces périphériques)."""
    cleaned = text.strip().lower()
    decomposed = unicodedata.normalize("NFD", cleaned)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def compute_word_weight(word: str, difficulty: str) -> int:
    """Calcule le poids offensif d'un mot selon sa longueur et sa difficulté."""
    diff = difficulty if difficulty in DIFFICULTIES else "medium"
    return max(1, len(word) // 2 + DIFFICULTY_WEIGHT_BONUS[diff])


class WordSelector:
    """Sélecteur de mots garantissant l'absence de répétition immédiate par joueur."""

    def __init__(self, seed: Optional[int] = None) -> None:
        self._rng = random.Random(seed)
        self._last_by_player: Dict[str, str] = {}

    def pick_word(self, difficulty: str = "medium", player_id: str = "GLOBAL") -> Tuple[str, int]:
        """Tire un mot aléatoire pour `difficulty` différent du précédent pour `player_id`."""
        diff = difficulty if difficulty in WORD_POOLS else "medium"
        pool: List[str] = list(WORD_POOLS[diff])
        previous = self._last_by_player.get(player_id)
        if previous in pool and len(pool) > 1:
            pool.remove(previous)
        chosen = self._rng.choice(pool)
        self._last_by_player[player_id] = chosen
        return chosen, compute_word_weight(chosen, diff)
