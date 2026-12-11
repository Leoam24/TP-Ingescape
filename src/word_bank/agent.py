"""Agent Ingescape WordBank : fournit les mots aux joueurs et au GameEngine."""

from __future__ import annotations

import threading

from src.common.config import DIFFICULTIES
from src.common.igs_helpers import (
    build_base_arg_parser,
    require_ingescape,
    run_event_loop,
    start_agent,
)
from src.word_bank.words import WordSelector

try:
    import ingescape as igs
except ImportError:  # pragma: no cover
    igs = None  # type: ignore[assignment]


class WordBankAgent:
    """Encapsule l'état et les callbacks Ingescape de l'agent WordBank."""

    def __init__(self, selector: WordSelector | None = None) -> None:
        self.selector = selector or WordSelector()
        self.difficulty = "medium"
        self._lock = threading.Lock()

    def register(self, agent_name: str = "WordBank") -> None:
        """Déclare le modèle IOP, attributs et services de WordBank."""
        require_ingescape()
        igs.agent_set_name(agent_name)
        igs.definition_set_package("lexisiege::data")
        igs.definition_set_class("WordBank")
        igs.definition_set_version("1.0.0")
        igs.definition_set_description("Dictionnaire et generateur de mots adaptatifs")

        igs.input_create("difficulty", igs.STRING_T, "medium")
        igs.input_create("next_word_trigger", igs.IMPULSION_T, None)
        igs.output_create("next_word", igs.STRING_T, "")
        igs.output_create("word_weight", igs.INTEGER_T, 1)
        igs.attribute_create("language", igs.STRING_T, "fr")

        igs.observe_input("difficulty", self._on_difficulty, None)
        igs.observe_input("next_word_trigger", self._on_next_word_trigger, None)

        igs.service_init("request_word", self._on_request_word, None)
        igs.service_arg_add("request_word", "player_id", igs.STRING_T)
        igs.service_arg_add("request_word", "difficulty", igs.STRING_T)
        igs.service_reply_add("request_word", "word_assigned")
        igs.service_reply_arg_add("request_word", "word_assigned", "player_id", igs.STRING_T)
        igs.service_reply_arg_add("request_word", "word_assigned", "word", igs.STRING_T)
        igs.service_reply_arg_add("request_word", "word_assigned", "weight", igs.INTEGER_T)

    def _emit_word(self, player_id: str, difficulty: str) -> tuple[str, int]:
        with self._lock:
            word, weight = self.selector.pick_word(difficulty, player_id=player_id)
        igs.output_set_string("next_word", word)
        igs.output_set_int("word_weight", weight)
        return word, weight

    def _on_difficulty(
        self, _iop_type: int, _name: str, _vtype: int, value: object, _data: object
    ) -> None:
        if isinstance(value, str) and value.lower() in DIFFICULTIES:
            with self._lock:
                self.difficulty = value.lower()

    def _on_next_word_trigger(
        self, _iop_type: int, _name: str, _vtype: int, _value: object, _data: object
    ) -> None:
        with self._lock:
            diff = self.difficulty
        self._emit_word("GLOBAL", diff)

    def _on_request_word(
        self,
        sender_name: str,
        _sender_uuid: str,
        _service_name: str,
        arguments: tuple,
        token: str,
        _data: object,
    ) -> None:
        player_id = str(arguments[0]) if len(arguments) > 0 and arguments[0] else "P1"
        req_diff = (
            str(arguments[1]).lower()
            if len(arguments) > 1 and arguments[1]
            else self.difficulty
        )
        word, weight = self._emit_word(player_id, req_diff)
        igs.service_call(sender_name, "word_assigned", (player_id, word, weight), token or "")


def main() -> None:
    parser = build_base_arg_parser("Agent WordBank pour LexiSiege", "WordBank")
    args = parser.parse_args()
    agent = WordBankAgent()
    agent.register(args.name)
    stop_event = start_agent(
        args.name, device=args.device, port=args.port, ip_address=args.ip, verbose=args.verbose
    )
    run_event_loop(stop_event)


if __name__ == "__main__":
    main()
