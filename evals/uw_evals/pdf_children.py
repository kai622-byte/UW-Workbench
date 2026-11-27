"""What the PDF reader's child runs in place of `app.agent.pdf._read`, for tests only. A
spawned child imports its target by name, so these live in a module, not a test file."""

from __future__ import annotations

import os
import signal


def exits_without_answering(*_: object) -> None:
    os._exit(3)


def ends_past_its_processor_time(*_: object) -> None:
    os.kill(os.getpid(), signal.SIGXCPU)
    os._exit(4)  # only if the signal did not end it: the test then fails, it does not hang
