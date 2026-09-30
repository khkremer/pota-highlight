"""Runs the spot poller and the WSJT-X listener, and watches both."""
from __future__ import annotations

import logging
import signal
import threading
import time

from .config import Config
from .highlighter import Highlighter
from .parks import HuntedParks
from .qsolog import QsoLogger
from .spots import SpotBoard, SpotPoller

log = logging.getLogger(__name__)

CHECK_INTERVAL = 5


class Worker:
    """A thread that must keep calling beat(); if it dies or goes quiet, we exit."""

    def __init__(self, name, target, stop, max_silence):
        self.name = name
        self.max_silence = max_silence
        self.last_beat = time.monotonic()
        self._target = target
        self._stop = stop
        self.thread = threading.Thread(target=self._run, name=name, daemon=True)

    def beat(self):
        self.last_beat = time.monotonic()

    def _run(self):
        try:
            self._target(self._stop, self.beat)
        except Exception:
            log.exception("%s thread crashed", self.name)

    def problem(self):
        if not self.thread.is_alive():
            return "stopped"
        silence = time.monotonic() - self.last_beat
        if silence > self.max_silence:
            return f"unresponsive for {silence:.0f} s"
        return None


def run(config: Config) -> int:
    """Runs until SIGTERM/SIGINT (exit 0) or until a worker fails (exit 1).

    Exiting on failure is deliberate: systemd restarts the service.
    """
    stop = threading.Event()
    board = SpotBoard(config.extra_calls, config.logger_grace)
    parks = HuntedParks(config.hunted_parks_file)
    parks.refresh()
    poller = SpotPoller(config, board)
    qso_logger = None
    if config.logger_address:
        qso_logger = QsoLogger(config, board)
        log.info("sending QSOs with activators to %s:%d",
                 config.logger_address, config.logger_port)
    highlighter = Highlighter(config, board, parks, qso_logger)

    workers = [
        # a poll cycle can take the interval plus a timed-out request (and DNS)
        Worker("spots", poller.run, stop, 2 * config.poll_interval + config.request_timeout + 60),
        Worker("wsjtx", highlighter.run, stop, 60),
    ]

    def on_signal(signum, _frame):
        log.info("received %s, shutting down", signal.Signals(signum).name)
        stop.set()

    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)

    for worker in workers:
        worker.thread.start()

    exit_code = 0
    while not stop.wait(CHECK_INTERVAL):
        for worker in workers:
            problem = worker.problem()
            if problem:
                log.error("%s thread %s; exiting so the service gets restarted",
                          worker.name, problem)
                exit_code = 1
                stop.set()
                break

    for worker in workers:
        worker.thread.join(timeout=10)
    if qso_logger:
        qso_logger.close()
    return exit_code
