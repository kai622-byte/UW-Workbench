"""The work that follows an email: a mailbox check ends only when it is done, and work that
fails says so on the submission (`app.intake.poll`, `app.listeners`)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import uuid
from collections.abc import Callable
from concurrent.futures import Future
from pathlib import Path

import pytest
from app import listeners
from app.enums import EmailStatus, Stage
from app.intake import poll
from app.models import EmailSubmission, InboundEmail, Score, Submission
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from uw_evals.dataset import SampleInbox as Inbox

DEPLOY = Path(__file__).resolve().parents[2] / "infra/azure/deploy-review.sh"

# `python -m app.intake.poll` to its end, with the answer-key stand-in as the model.
CHECK = """
import runpy, sys
from datetime import date
from app import llm
from uw_evals.answer_key_model import AnswerKeyModel
from uw_evals.dataset import SampleInbox

inbox = SampleInbox(date.fromisoformat(sys.argv.pop()))
model = AnswerKeyModel(inbox.dataset, inbox.emails + inbox.extra)
llm.get_client = lambda: model
runpy.run_module("app.intake.poll", run_name="__main__")
"""


def test_a_mailbox_check_ends_with_its_email_triaged(
    tmp_path: Path, inbox: Inbox, engine: Engine, restore_seeded_book: Callable[[], None]
) -> None:
    (tmp_path / inbox.standard.filename).write_bytes(inbox.standard.data)
    settings = os.environ | {"MAILBOX_DIR": str(tmp_path), "INTAKE_MAILBOX": ""}
    command = [sys.executable, "-c", CHECK, inbox.dataset.as_of.isoformat()]
    try:
        check = subprocess.run(command, env=settings, capture_output=True, text=True, timeout=120)
        assert check.returncode == 0, check.stderr
        with Session(engine) as db:
            assert db.scalars(select(InboundEmail.status)).all() == [EmailStatus.PROCESSED]
            submission = db.scalars(
                select(Submission).join(
                    EmailSubmission, EmailSubmission.submission_id == Submission.id
                )
            ).one()
            assert submission.stage == Stage.TRIAGED, check.stderr
            assert submission.attention == []
            scores = select(func.count()).where(Score.submission_id == submission.id)
            assert db.scalar(scores) == 1  # each job ran in its turn, so nothing scored twice
    finally:
        restore_seeded_book()


# `poll.main()` to its end, in a program of its own: only there is the forced end real, and so
# is the wait. The check, its jobs and the clock are stand-ins. The check reads for 1000 s, then
# asks for the jobs that `asks` lists under "check". A job with an entry of its own in `asks` waits
# until 300 s more have passed, asks for those, and is done. Any other job hangs, but "d", which
# ends just as the program starts to name what it gives up on. The clock moves when the program
# sleeps, and a little when it is read, so that a loop which never sleeps ends too.
HUNG = """
import json, logging, os, sys, threading, time
from types import SimpleNamespace
from app import listeners
from app.intake import poll
from sqlalchemy.orm import Session

ending, asks = sys.argv.pop(), json.loads(sys.argv.pop())
now, halfway, naming = 0.0, threading.Event(), threading.Event()

def ask(who):
    with Session() as db:  # with nothing to write, it needs no database
        jobs = [listeners.Pending(job, f"file-{job}", "org", None) for job in asks[who]]
        listeners.queue(db, jobs)
        db.commit()

def check(_organisation):
    global now
    now += 1000  # reading, which is no part of the wait
    ask("check")
    if ending == "fails":
        raise ConnectionError("the mailbox did not answer")
    # The count is of new emails. One that a check stored but could not move is worked by the next
    # check, which does not count it: there is work to wait for although nothing is new. The limit
    # is one for the check, however many it counts: three, so that a limit for each email shows.
    return 0 if ending == "finds nothing new" else 3

def run(job):
    halfway.wait()
    if job.target in asks:
        ask(job.target)
    else:
        (naming if job.target == "d" else threading.Event()).wait()

def named(record):  # called for each line the check logs, before it is written
    if record.msg.startswith("gave up"):
        naming.set()
        while any(job.target == "d" for job in list(listeners.unfinished.values())):
            time.sleep(0.01)
    return True

def monotonic():
    global now
    now += 0.0001
    return now

def sleep(seconds):
    global now
    now += seconds
    print(now, flush=True)
    if now > 1900:
        os._exit(2)  # it goes on
    if now > 1300:
        halfway.set()
        while any(job.target in asks for job in list(listeners.unfinished.values())):
            time.sleep(0.01)

logging.getLogger("app.intake.poll").addFilter(named)
listeners.run, poll.check = run, check
poll.time = SimpleNamespace(monotonic=monotonic, sleep=sleep)
poll.main()
"""
FAILURE = "ConnectionError: the mailbox did not answer"


def _check(
    asks: dict[str, list[str]], ending: str, *arguments: str
) -> tuple[int, list[float], list[str]]:
    """How the program ended, the clock after each sleep, and its log."""
    command = [sys.executable, "-c", HUNG, *arguments, json.dumps(asks), ending]
    # A program that waits for a hung job is killed here, and the test fails.
    ended = subprocess.run(command, capture_output=True, text=True, timeout=30)
    return ended.returncode, [float(now) for now in ended.stdout.split()], ended.stderr.splitlines()


@pytest.mark.parametrize("ending", ["answers", "finds nothing new", "fails"])
@pytest.mark.parametrize(
    ("asks", "hung"),
    [
        ({"check": ["a"]}, ["a"]),
        # "c" is the same job for the same submission, twice over: each one is waited for
        ({"check": ["a"], "a": ["b"], "b": ["d", "c", "c"]}, ["d", "c", "c"]),
    ],
    ids=["one job hangs", "a chain of jobs ends in three that hang"],
)
def test_a_check_gives_up_after_600_seconds_and_names_the_jobs(
    asks: dict[str, list[str]], hung: list[str], ending: str
) -> None:
    code, clock, log = _check(asks, ending)
    assert code == 1, log
    assert clock[0] < 1001  # it looks again soon, so it ends soon after the last job
    assert clock[-1] == pytest.approx(1600, abs=1)  # one limit, from the end of the reading
    errors = [f"ERROR:app.intake.poll:gave up on {job} for submission file-{job}" for job in hung]
    errors.append("ERROR:app.intake.poll:ended by force after 600 s")
    assert [line for line in log if line.startswith("ERROR")] == errors
    # A forced end prints no traceback: the error of the check is in the log, or nowhere.
    assert log[-1] == (FAILURE if ending == "fails" else errors[-1])


def test_a_failed_check_that_left_no_work_ends_at_once_with_its_error() -> None:
    code, clock, log = _check({"check": []}, "fails")
    assert (code, clock) == (1, [])
    assert log[-1] == FAILURE


@pytest.mark.parametrize("ending", ["answers", "fails"])
def test_a_repeating_check_does_not_wait(ending: str) -> None:
    code, clock, log = _check({"check": ["a"]}, ending, "--every", "200")
    assert (code, clock) == (2, [1200, 2400]), log  # two checks, with only the pause between


def test_a_job_done_before_it_is_noted_does_not_stay_open(monkeypatch: pytest.MonkeyPatch) -> None:
    done: Future[None] = Future()
    done.set_result(None)  # its thread was faster than the one that handed it over
    monkeypatch.setattr(listeners, "mode", "background")
    monkeypatch.setattr(listeners, "unfinished", {}, raising=False)  # the old code has no list
    monkeypatch.setattr(listeners._executor, "submit", lambda *_: done)
    with Session() as db:  # with nothing to write, it needs no database
        listeners.queue(db, [listeners.Pending("work", uuid.uuid4(), uuid.uuid4(), None)])
        db.commit()
    assert listeners.unfinished == {}


def test_the_wait_fits_the_time_limit_of_the_scheduled_check() -> None:
    before_its_command, command, _ = DEPLOY.read_text().partition('"app.intake.poll"')
    assert command, "the scheduled check is no longer in the script"
    limit = int(re.findall(r"replicaTimeout: (\d+)", before_its_command)[-1])
    assert limit > poll.FOLLOW_ON_SECONDS


@pytest.mark.parametrize("fails", ["before its save", "just after it"])
def test_work_that_fails_leaves_a_note_on_the_submission(
    fails: str, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    submission = db.scalars(select(Submission).order_by(Submission.reference).limit(1)).one()
    before, version = list(submission.attention), submission.version
    job = listeners.Pending("work", submission.id, submission.organisation_id, None)

    def work(session: Session, written: Submission, _payload: object) -> None:
        written.reference = "set by the work"
        listeners.queue(session, [job])
        if fails == "before its save":
            raise ValueError

    def refuse(*_: object) -> None:  # as Python does when the program is over
        raise RuntimeError("cannot schedule new futures after interpreter shutdown")

    on_the_test = sessionmaker(db.connection(), join_transaction_mode="create_savepoint")
    monkeypatch.setattr(listeners, "get_sessionmaker", lambda: on_the_test)
    monkeypatch.setattr(listeners, "resolve", lambda _target: work)
    monkeypatch.setattr(listeners, "mode", "background")
    # A failing job is itself open. The old code has no list of them.
    monkeypatch.setattr(listeners, "unfinished", {Future(): job}, raising=False)
    # Work that is undone asks for nothing: the note could not be saved if it did.
    monkeypatch.setattr(listeners._executor, "submit", refuse)
    listeners.run(job)
    db.refresh(submission)
    assert [note["code"] for note in submission.attention[len(before) :]] == ["listener_failed"]
    assert submission.version == version + 1  # whoever has the file open is told
    assert (submission.reference == "set by the work") == (fails == "just after it")
