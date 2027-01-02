"""The text of a PDF the page reading returned (depth contract 17, amendment point 19).

A PDF from the web is an untrusted file, and the thread that follows the run's session
also keeps the run's deadline, so it is read in a child process that is killed when it
overruns. The child is spawned and imports pypdf and app.pdf_text, which itself imports
pypdf only, and nothing else of the workbench. It sets limits on its own memory and
processor time where the platform enforces them. Past any limit the whole PDF is refused,
never cut short: a quote from a page left out would read as "source not found".
"""

from __future__ import annotations

import base64
import binascii
import contextlib
import logging
import math
import multiprocessing
import pickle
import signal
import threading
import time
from collections.abc import Callable
from multiprocessing.connection import Connection
from typing import Any

log = logging.getLogger(__name__)

PDF_UNREAD = "The page reading returned a PDF with no text that could be read"
PDF_TOO_LARGE = "The page reading returned a PDF too large to read"

# Bounds on an untrusted file from the web, read while a run waits; past any, refused whole.
MAX_PDF_BYTES = 10 * 1024 * 1024
MAX_PDF_PAGES = 300
MAX_PDF_CHARS = 2_000_000
MAX_PDF_SECONDS = 20.0  # in all, from when the reader is free, the child's start included
MAX_PDF_MEMORY = 512 * 1024**2  # the child's address space, where the platform enforces it
EXIT_SECONDS = 1.0  # how long a child that answered is given to exit before it is killed

_TEXT, _TOO_LARGE, _UNREAD = "text", "too_large", "unread"

# One PDF at a time in an API process: the agents' threads share one container's memory.
_ONE_AT_A_TIME = threading.BoundedSemaphore(1)


def text_of(encoded: str) -> tuple[str | None, str | None]:
    """A PDF given as base64: its pages' text joined by a blank line, or why there is none."""
    if len(encoded) > 4 * -(-MAX_PDF_BYTES // 3):  # the base64 length of MAX_PDF_BYTES
        return None, PDF_TOO_LARGE
    try:
        data = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        return None, PDF_UNREAD
    with _ONE_AT_A_TIME:
        outcome, texts = _in_child(data)
    if outcome == _TOO_LARGE:
        return None, PDF_TOO_LARGE
    if outcome != _TEXT or not any(text.strip() for text in texts):
        return None, PDF_UNREAD
    return "\n\n".join(texts), None


def _in_child(data: bytes, target: Callable[..., None] | None = None) -> tuple[str, list[str]]:
    """Whatever goes wrong with the child is one failed page reading, never a failed run.
    `target` is what the child runs, `_read` but in tests."""
    deadline = time.monotonic() + MAX_PDF_SECONDS
    context = multiprocessing.get_context("spawn")
    try:
        receiving, sending = context.Pipe(duplex=False)
    except OSError as exc:  # no file descriptors left
        log.warning("the PDF reader could not start (%s)", type(exc).__name__)
        return _UNREAD, []
    child = context.Process(
        target=target or _read,
        args=(
            data,
            MAX_PDF_PAGES,
            MAX_PDF_CHARS,
            MAX_PDF_MEMORY,
            max(1, math.ceil(MAX_PDF_SECONDS)),
            sending,
        ),
        daemon=True,
    )
    answered = False
    try:
        try:
            child.start()
        except Exception as exc:  # no process, no memory, a pipe refused: kinds vary
            log.warning("the PDF reader could not start (%s)", type(exc).__name__)
            return _UNREAD, []
        sending.close()  # the child's end: its exit is then seen here as the pipe closing
        if not receiving.poll(max(deadline - time.monotonic(), 0)):
            return _TOO_LARGE, []
        answered = True  # it answered or it died: either way it is ending by itself
        try:
            outcome, texts = receiving.recv()
        except (OSError, pickle.UnpicklingError) as exc:
            log.warning("the PDF reader's answer could not be read (%s)", type(exc).__name__)
            return _UNREAD, []
        except EOFError:
            # It died without answering: past its processor limit, or broken by the file.
            child.join(timeout=EXIT_SECONDS)
            over_time = getattr(signal, "SIGXCPU", None)
            killed = over_time is not None and child.exitcode == -over_time
            return (_TOO_LARGE if killed else _UNREAD), []
        return str(outcome), list(texts)
    finally:
        if child.pid is not None:
            if answered:
                child.join(timeout=EXIT_SECONDS)
            if child.is_alive():
                child.kill()
            child.join()
            child.close()
        receiving.close()
        sending.close()


def _read(
    data: bytes,
    max_pages: int,
    max_chars: int,
    memory: int,
    cpu_seconds: int,
    sending: Connection,
) -> None:
    """In the child: the pages' text, or which refusal applies. Limits come as arguments,
    since a spawned child reads this module afresh."""
    _limit(memory, cpu_seconds)
    try:
        import io

        from pypdf import PdfReader

        from app.pdf_text import page_text

        pages = PdfReader(io.BytesIO(data)).pages
        if len(pages) > max_pages:
            sending.send((_TOO_LARGE, []))
            return
        texts: list[str] = []
        chars = 0
        for page in pages:
            text = page_text(page)
            chars += len(text)
            if chars > max_chars:
                sending.send((_TOO_LARGE, []))
                return
            texts.append(text)
        sending.send((_TEXT, texts))
    except MemoryError:
        sending.send((_TOO_LARGE, []))
    except Exception:  # pypdf raises many kinds for a damaged file
        sending.send((_UNREAD, []))
    finally:
        sending.close()


def _limit(memory: int, cpu_seconds: int) -> None:
    """Address space and processor time, each where the platform enforces it; macOS
    refuses an address-space limit, and there the parent's kill is the bound."""
    try:
        import resource
    except ImportError:
        return
    wanted: list[tuple[Any, tuple[int, int]]] = [
        (resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds + 1))
    ]
    if hasattr(resource, "RLIMIT_AS"):
        wanted.append((resource.RLIMIT_AS, (memory, memory)))
    for which, amounts in wanted:
        with contextlib.suppress(ValueError, OSError):
            resource.setrlimit(which, amounts)
