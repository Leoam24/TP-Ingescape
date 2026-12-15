"""Helpers communs pour initialiser, mapper et exécuter un agent Ingescape."""

from __future__ import annotations

import argparse
import signal
import threading
import time
from typing import Callable, Optional

from src.common.config import DEFAULT_PORT

try:
    import ingescape as igs
except ImportError:  # Permet l'importation en tests unitaires hors-ligne
    igs = None  # type: ignore[assignment]


def require_ingescape() -> None:
    """Vérifie que le module Python `ingescape` est installé."""
    if igs is None:
        raise RuntimeError(
            "Le module 'ingescape' est introuvable. Installez-le via: pip install ingescape"
        )


def build_base_arg_parser(description: str, default_name: str) -> argparse.ArgumentParser:
    """Construit un parser CLI standard pour tous les agents LexiSiege."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--name", default=default_name, help="Nom de l'agent Ingescape")
    parser.add_argument("--device", default=None, help="Interface réseau (ex: Wi-Fi, eth0, lo)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Port de découverte UDP")
    parser.add_argument("--ip", default=None, help="Adresse IP explicite (ex: 127.0.0.1)")
    parser.add_argument("--verbose", action="store_true", help="Active les logs console Ingescape")
    return parser


def resolve_network_device(preferred: Optional[str] = None) -> Optional[str]:
    """Sélectionne l'interface réseau Ingescape la plus adaptée."""
    require_ingescape()
    if preferred:
        return preferred
    devices = igs.net_devices_list() or []
    for dev in devices:
        low = dev.lower()
        if "loopback" not in low and low not in ("lo", "lo0"):
            return dev
    return devices[0] if devices else None


def start_agent(
    agent_name: str,
    device: Optional[str] = None,
    port: int = DEFAULT_PORT,
    ip_address: Optional[str] = None,
    verbose: bool = False,
) -> threading.Event:
    """Démarre l'agent Ingescape et retourne un Event signalant l'arrêt."""
    require_ingescape()
    stop_event = threading.Event()

    igs.log_set_console(True)
    igs.log_set_console_level(igs.LOG_INFO if verbose else igs.LOG_WARN)

    def _on_forced_stop(_my_data: object) -> None:
        stop_event.set()

    igs.observe_forced_stop(_on_forced_stop, None)

    if ip_address:
        igs.start_with_ip(ip_address, port)
    else:
        chosen = resolve_network_device(device)
        if chosen:
            igs.start_with_device(chosen, port)
        else:
            igs.start_with_ip("127.0.0.1", port)

    def _sig_handler(_signum: int, _frame: object) -> None:
        stop_event.set()

    signal.signal(signal.SIGINT, _sig_handler)
    signal.signal(signal.SIGTERM, _sig_handler)
    igs.info(f"[{agent_name}] Agent démarré sur le port {port}")
    return stop_event


def safe_mapping_add(from_input: str, to_agent: str, with_output: str) -> None:
    """Ajoute un mapping Ingescape en ignorant les doublons déjà actifs."""
    require_ingescape()
    try:
        igs.mapping_add(from_input, to_agent, with_output)
    except Exception as exc:  # pragma: no cover - dépend du runtime Ingescape
        igs.warn(f"Mapping ignoré ({from_input} <- {to_agent}.{with_output}): {exc}")


def run_event_loop(
    stop_event: threading.Event,
    on_tick: Optional[Callable[[], None]] = None,
    tick_interval_s: float = 0.2,
) -> None:
    """Boucle principale non-bloquante jusqu'à arrêt propre."""
    require_ingescape()
    try:
        while not stop_event.is_set() and igs.is_started():
            if on_tick is not None:
                on_tick()
            time.sleep(tick_interval_s)
    finally:
        if igs.is_started():
            igs.stop()
