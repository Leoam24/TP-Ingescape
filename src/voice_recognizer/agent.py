"""Agent Ingescape VoiceRecognizer (Mode Vocal avec fallback --mock sans micro)."""

from __future__ import annotations

import threading
import time

from src.common.config import STATE_IDLE, STATE_VOCAL_TRAINING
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


class VoiceRecognizerAgent:
    """Capture la parole (ou simule en --mock) et publie `recognized_word`."""

    def __init__(self, language: str = "fr-FR", mock_mode: bool = False) -> None:
        self.language = language
        self.mock_mode = mock_mode
        self.target_word = ""
        self.game_state = STATE_IDLE
        self._word_started_at = time.monotonic()
        self._lock = threading.Lock()

    def register(self, agent_name: str = "VoiceRecognizer") -> None:
        require_ingescape()
        igs.agent_set_name(agent_name)
        igs.definition_set_package("lexisiege::audio")
        igs.definition_set_class("VoiceRecognizer")
        igs.definition_set_version("1.0.0")
        igs.definition_set_description("Agent optionnel de reconnaissance vocale (Mode Vocal)")

        igs.input_create("target_word", igs.STRING_T, "")
        igs.input_create("game_state", igs.STRING_T, STATE_IDLE)
        igs.output_create("recognized_word", igs.STRING_T, "")
        igs.output_create("speech_confidence", igs.DOUBLE_T, 0.0)
        igs.output_create("speech_latency_ms", igs.INTEGER_T, 0)

        igs.attribute_create("language", igs.STRING_T, self.language)
        igs.attribute_create("mock_mode", igs.BOOL_T, self.mock_mode)

        igs.observe_input("target_word", self._on_target_word, None)
        igs.observe_input("game_state", self._on_game_state, None)

        safe_mapping_add("target_word", "GameEngine", "current_word_p1")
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

    def publish_recognition(self, word: str, confidence: float) -> None:
        with self._lock:
            latency_ms = max(100, int((time.monotonic() - self._word_started_at) * 1000))
        igs.output_set_double("speech_confidence", confidence)
        igs.output_set_int("speech_latency_ms", latency_ms)
        igs.output_set_string("recognized_word", f"{word.strip()}|{confidence:.2f}|{latency_ms}")


def _run_mock_loop(agent: VoiceRecognizerAgent, stop_event: threading.Event) -> None:
    print("[VoiceRecognizer] Mode --mock actif : saisissez le mot prononcé (Entrée pour valider).")
    last_word = ""
    while not stop_event.is_set() and igs.is_started():
        with agent._lock:
            state = agent.game_state
            target = agent.target_word
        if state == STATE_VOCAL_TRAINING and target and target != last_word:
            print(f"\n[Vocal] Prononcez : {target}")
            last_word = target
        try:
            spoken = input("vocal> ").strip()
        except EOFError:
            break
        if spoken and state == STATE_VOCAL_TRAINING:
            agent.publish_recognition(spoken, 0.95)


def _run_microphone_loop(agent: VoiceRecognizerAgent, stop_event: threading.Event) -> None:
    try:
        import speech_recognition as sr  # type: ignore[import-not-found]
    except ImportError:
        print(
            "[VoiceRecognizer] 'SpeechRecognition' / PyAudio absent — bascule en mode --mock."
        )
        _run_mock_loop(agent, stop_event)
        return

    recognizer = sr.Recognizer()
    mic = sr.Microphone()
    with mic as source:
        recognizer.adjust_for_ambient_noise(source, duration=0.5)

    while not stop_event.is_set() and igs.is_started():
        with agent._lock:
            active = agent.game_state == STATE_VOCAL_TRAINING
            target = agent.target_word
        if not active or not target:
            time.sleep(0.2)
            continue
        try:
            with mic as source:
                audio = recognizer.listen(source, timeout=3.0, phrase_time_limit=3.0)
            transcript = recognizer.recognize_google(audio, language=agent.language)
            agent.publish_recognition(transcript, 0.90)
        except Exception:
            continue


def main() -> None:
    parser = build_base_arg_parser("Agent VoiceRecognizer pour LexiSiege", "VoiceRecognizer")
    parser.add_argument("--language", default="fr-FR", help="Langue ASR (ex: fr-FR)")
    parser.add_argument(
        "--mock", action="store_true", help="Simule la voix au clavier (tests sans micro)"
    )
    args = parser.parse_args()

    agent = VoiceRecognizerAgent(language=args.language, mock_mode=args.mock)
    agent.register(args.name)
    stop_event = start_agent(
        args.name, device=args.device, port=args.port, ip_address=args.ip, verbose=args.verbose
    )

    try:
        if args.mock:
            _run_mock_loop(agent, stop_event)
        else:
            _run_microphone_loop(agent, stop_event)
    finally:
        stop_event.set()
        if igs.is_started():
            igs.stop()


if __name__ == "__main__":
    main()
