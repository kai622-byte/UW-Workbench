"""OFAC's published lists (depth contract section 21): reading the files, the comparison,
who answers, and keeping the copy. The files are invented rows laid out as OFAC's are
(`tests/fixtures/ofac/`); no test asks the service."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterator
from datetime import date
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import httpx
import pytest
from app import listeners
from app.config import get_settings
from app.outside import ofac
from app.outside import sanctions as source
from app.storage import LocalStore

FIXTURES = Path(__file__).parent / "fixtures" / "ofac"
FILE_STORE_PATH = "/Published/invented/2026-10-01/invented/"
PUBLICATION_LISTS = "consolidated-2026-10-28-2-sdn-2026-11-02-5"

# Every name in the fixtures, each invented for these tests. A row taken from OFAC's real
# lists would add a name not here, and the test below fails.
INVENTED = {
    "VELMORA TIDEWATER SHIPPING LTD.",
    "QUARRENDALE, Osric",
    "BRISKWATER MERIDIAN",
    "CALDERWYN SKYWORKS 7",
    "PENHALLOW ASHGROVE TRADING HOUSE",
    "VELMORA TIDE SHIPPING",
    "GRENNICK ARDMORE SUPPLY",
    "ASHGROVE PENHALLOW TRADERS",
    "ORMSKELL VANTAGE INDUSTRIES",
    "TRENVALE, Ysolde",
    "ORMSKELL VANTAGE GROUP",
}


def fixture_files() -> dict[str, bytes]:
    return {name: (FIXTURES / name).read_bytes() for name in ofac.FILES}


def fixture_dates(sdn: date | None = None, consolidated: date | None = None) -> dict[str, Any]:
    found = {
        each.key: ofac.dated((FIXTURES / each.export).read_bytes(), each.export)
        for each in ofac.LISTS
    }
    if sdn:
        found["sdn"] = ofac.Dated(sdn, found["sdn"].entries)
    if consolidated:
        found["consolidated"] = ofac.Dated(consolidated, found["consolidated"].entries)
    return found


def marked(mark: str) -> dict[str, bytes]:
    """The fixture files with one invented remark changed: another publication's content."""
    files = fixture_files()
    old = b"Invented entry for tests."
    assert old in files["SDN.CSV"]
    files["SDN.CSV"] = files["SDN.CSV"].replace(old, f"Invented entry for tests, {mark}.".encode())
    return files


def keep(files: dict[str, bytes], dated: dict[str, Any], store: LocalStore) -> Any:
    return source.register(files, dated, store)[1]


class Service(httpx.BaseTransport):
    """OFAC's list service as seen on 30 November 2026: each export redirects to the file
    store, which answers with the file. `failing` names files that answer 503."""

    def __init__(
        self, exports: dict[str, bytes] | None = None, failing: tuple[str, ...] = ()
    ) -> None:
        self.files = {**fixture_files(), **(exports or {})}
        for each in ofac.LISTS:
            self.files.setdefault(each.export, (FIXTURES / each.export).read_bytes())
        self.failing = failing
        self.asked: list[str] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        self.asked.append(f"{request.url.host} {name}")
        if request.url.host == httpx.URL(ofac.EXPORTS).host:
            target = f"https://{ofac.FILE_STORE}{FILE_STORE_PATH}{name}?signed=invented"
            return httpx.Response(302, headers={"Location": target})
        if name in self.failing:
            return httpx.Response(503)
        if request.headers.get("Range"):
            return httpx.Response(206, content=self.files[name][: ofac.HEAD_BYTES])
        return httpx.Response(200, content=self.files[name])

    def downloads(self) -> list[str]:
        return [a for a in self.asked if a.startswith(ofac.FILE_STORE) and a.endswith(".CSV")]


@pytest.fixture(autouse=True)
def no_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    """A test fails if it opens a connection to the service or its file store."""
    real = httpx.HTTPTransport.handle_request

    def guarded(self: httpx.HTTPTransport, request: httpx.Request) -> httpx.Response:
        if request.url.host in ofac.HOSTS:
            raise AssertionError(f"a test called OFAC's list service: {request.url.host}")
        return real(self, request)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", guarded)


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[LocalStore]:
    """A store of the test's own, holding no publication."""
    found = LocalStore(tmp_path)
    monkeypatch.setattr(source, "get_store", lambda: found)
    monkeypatch.setattr(source, "_hint", 0)
    source.forget()
    yield found
    source.forget()


def _setting(monkeypatch: pytest.MonkeyPatch, on: bool) -> Iterator[None]:
    monkeypatch.setenv("LIVE_SANCTIONS_LISTS", "true" if on else "false")
    get_settings.cache_clear()
    yield
    monkeypatch.setenv("LIVE_SANCTIONS_LISTS", "false")  # as the suite has it (conftest)
    get_settings.cache_clear()


@pytest.fixture
def live(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """The setting on, outside the seed (which runs with listeners off)."""
    monkeypatch.setattr(listeners, "mode", "inline")
    yield from _setting(monkeypatch, True)


@pytest.fixture
def off(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(listeners, "mode", "inline")
    yield from _setting(monkeypatch, False)


# -- the fixtures are invented ---------------------------------------------------------------


def test_every_name_in_the_fixtures_is_an_invented_one() -> None:
    names = set()
    for each in ofac.LISTS:
        for row in csv.reader(io.StringIO((FIXTURES / each.entries).read_text(), newline="")):
            if len(row) == ofac.ENTRY_COLUMNS:
                names.add(row[1])
        for row in csv.reader(io.StringIO((FIXTURES / each.alternates).read_text(), newline="")):
            if len(row) == ofac.ALTERNATE_COLUMNS:
                names.add(row[3])
    assert names == INVENTED


# -- reading the files -----------------------------------------------------------------------


def test_reading_both_lists_with_every_kind_programmes_and_alternate_names() -> None:
    entries = {e.number: e for e in ofac.read(fixture_files(), fixture_dates())}
    assert {e.list for e in entries.values()} == {"sdn", "consolidated"}
    assert len(entries) == 7
    assert [entries[n].kind for n in (990001, 990002, 990003, 990004)] == [
        "entity",
        "individual",
        "vessel",
        "aircraft",
    ]
    assert entries[990002].programmes == ("TESTPROG-A", "TESTPROG-B")
    assert entries[990001].name == "VELMORA TIDEWATER SHIPPING LTD."  # "-0-" blanks set aside
    assert entries[990005].alternates == (
        ("f.k.a.", "GRENNICK ARDMORE SUPPLY"),
        ("n.k.a.", "ASHGROVE PENHALLOW TRADERS"),
    )
    assert entries[990101].list == "consolidated"
    assert entries[990101].alternates == (("a.k.a.", "ORMSKELL VANTAGE GROUP"),)


def test_the_date_and_count_are_read_from_the_head_of_each_export() -> None:
    dated = fixture_dates()
    assert dated["sdn"] == ofac.Dated(date(2026, 11, 2), 5)
    assert dated["consolidated"] == ofac.Dated(date(2026, 10, 28), 2)
    with pytest.raises(ofac.Unreadable, match=r"SDN\.XML"):
        ofac.dated(b"<sdnList></sdnList>", "SDN.XML")


@pytest.mark.parametrize(
    ("name", "line", "why"),
    [
        ("SDN.CSV", '990009,"ZZ INVENTED",-0- ,"X"', "4 columns, not 12"),
        ("SDN.CSV", '99000A,"ZZ INVENTED"' + ",-0- " * 10, "is not a number"),
        ("SDN.CSV", '990009,"ZZ INVENTED",submarine' + ",-0- " * 9, "kind 'submarine'"),
        ("ALT.CSV", '990077,880077,"aka","ZZ INVENTED",-0- ', "entry 990077 is not on the list"),
        ("ALT.CSV", '990001,880077,"alias","ZZ INVENTED",-0- ', "type 'alias'"),
        ("ALT.CSV", '990001,880077,"aka",-0- ,-0- ', "an alternate with no name"),
    ],
)
def test_a_malformed_row_is_refused_naming_the_file_and_line(
    name: str, line: str, why: str
) -> None:
    files = fixture_files()
    rows = files[name].decode().replace("\x1a", "")
    files[name] = (rows + line + "\r\n\x1a").encode()
    dated = fixture_dates()
    if name == "SDN.CSV":
        dated["sdn"] = ofac.Dated(dated["sdn"].published, dated["sdn"].entries + 1)
    with pytest.raises(ofac.Unreadable, match=rf"{name}, line \d+: .*{why}"):
        ofac.read(files, dated)


def test_files_of_another_publication_than_the_date_asked_are_refused() -> None:
    dated = fixture_dates()
    dated["consolidated"] = ofac.Dated(dated["consolidated"].published, 3)
    with pytest.raises(ofac.Unreadable, match=r"CONS_PRIM\.CSV holds 2 entries"):
        ofac.read(fixture_files(), dated)


# -- the comparison --------------------------------------------------------------------------


def _names() -> source.Names:
    dated = fixture_dates()
    entries = ofac.read(fixture_files(), dated)
    return source._ofac_names(entries, {k: d.published for k, d in dated.items()})


def test_a_name_close_to_an_entrys_own_name_is_a_possible_match() -> None:
    [(listed, score)] = _names().close("Velmora Tidewater Shippers")
    assert listed.name == "VELMORA TIDEWATER SHIPPING LTD." and listed.alternate is None
    assert listed.entry["kind"] == "entity" and listed.entry["list"] == "sdn"
    assert listed.entry["number"] == 990001 and listed.entry["published"] == "2026-11-02"
    assert 0.88 <= score < 1


def test_a_name_close_only_to_an_alternate_name_says_which_name_matched() -> None:
    [(listed, score)] = _names().close("Ashgrove Penhallow Traders LLC")
    assert listed.name == "ASHGROVE PENHALLOW TRADERS" and listed.alternate == "n.k.a."
    assert listed.entry["name"] == "PENHALLOW ASHGROVE TRADING HOUSE"
    assert listed.entry["programmes"] == ["TESTPROG-A", "TESTPROG-C"]
    assert score == 1


def test_a_name_under_the_threshold_is_no_match() -> None:
    assert _names().close("Velmora Tidewater Logistics") == []  # 72% alike
    assert _names().close("") == [] and _names().close("The Company LLC") == []


def test_the_bounds_skip_nothing_the_full_ratio_would_find() -> None:
    names = _names()
    listed = [*names._names, *source._stand_in_names()._names]
    screened = [n.name for n in listed] + [n.name[:-1] + "x" for n in listed] + ["Velmora"]
    both = source.Names(listed)
    for name in screened:
        mine = source.normalise(name)
        plain = {
            (n.order, n.name)
            for n in listed
            if mine and SequenceMatcher(None, mine, n.normalised).ratio() >= source.THRESHOLD
        }
        assert {(n.order, n.name) for n, _ in both.close(name)} == plain, name


# -- who answers -----------------------------------------------------------------------------


def test_with_the_setting_off_the_stand_in_answers_and_no_request_is_built(
    off: None, store: LocalStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("a request was built with the setting off")

    monkeypatch.setattr(ofac, "_client", refuse)
    answer = source.answering()
    assert answer.connector == "sanctions-stand-in" and answer.synthetic
    assert source.keep_today() == {"asked": 0}


def test_the_seed_screens_through_the_stand_in_whatever_the_setting_says(
    live: None, store: LocalStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    keep(fixture_files(), fixture_dates(), store)
    assert source.answering().connector == "ofac-lists"
    with listeners.off():
        assert not source.live()
        assert source.answering().connector == "sanctions-stand-in"


def test_with_the_setting_on_and_a_copy_held_ofacs_lists_answer_not_synthetic(
    live: None, store: LocalStore
) -> None:
    assert source.answering().names is None  # no copy held: nothing answers
    keep(fixture_files(), fixture_dates(), store)
    answer = source.answering()
    assert answer.connector == "ofac-lists" and not answer.synthetic
    assert answer.publication == source.publication_of(
        fixture_dates(), source.digest(fixture_files())
    )
    assert answer.publication.startswith(PUBLICATION_LISTS + "-")
    assert answer.names is not None and len(answer.names) == 11


# -- keeping the copy ------------------------------------------------------------------------


def _altered(name: str, old: bytes, new: bytes) -> bytes:
    data = (FIXTURES / name).read_bytes()
    assert old in data
    return data.replace(old, new)


def test_the_lists_are_downloaded_and_only_a_publication_not_held_before_is_kept(
    store: LocalStore,
) -> None:
    service = Service()
    outcome, held = source.refresh(store, service)
    assert outcome == "downloaded" and held is not None and held.number == 1
    assert service.asked[0] == f"{httpx.URL(ofac.EXPORTS).host} SDN.XML"
    assert len(service.downloads()) == 4
    assert source.refresh(store, service) == ("held", held)
    # The same day and counts, one alternate name corrected: a publication of its own.
    corrected = _altered("ALT.CSV", b"VELMORA TIDE SHIPPING", b"VELMORA TIDE SHIPPERS")
    outcome, later = source.refresh(store, Service({"ALT.CSV": corrected}))
    assert outcome == "downloaded" and later is not None and later.number == 2
    assert later.publication != held.publication
    assert later.publication.startswith(PUBLICATION_LISTS + "-")
    source._hint = 0  # a new process finds the newest by looking
    assert source.newest(store) == later
    first = source._file_key(held.sha256, "SDN.CSV")
    assert store.get(first) == (FIXTURES / "SDN.CSV").read_bytes()  # kept as downloaded


def test_a_publication_kept_before_that_comes_back_is_not_numbered_again(
    store: LocalStore,
) -> None:
    source.refresh(store, Service())
    corrected = _altered("ALT.CSV", b"VELMORA TIDE SHIPPING", b"VELMORA TIDE SHIPPERS")
    _, later = source.refresh(store, Service({"ALT.CSV": corrected}))
    # A stale answer of the file store: the first publication again.
    assert source.refresh(store, Service()) == ("older", later)
    assert source.newest(store) == later


def test_a_publication_dated_before_the_newest_is_not_kept(store: LocalStore) -> None:
    newer = _altered("SDN.XML", b"11/02/2026", b"11/09/2026")
    _, held = source.refresh(store, Service({"SDN.XML": newer}))
    content = Service({"SDN.CSV": marked("never held")["SDN.CSV"]})
    assert source.refresh(store, content) == ("older", held)
    assert source.newest(store) == held


def test_a_failed_download_is_asked_once_more_then_recorded_and_the_copy_held_answers(
    live: None, store: LocalStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    held = keep(fixture_files(), fixture_dates(), store)
    newer = (FIXTURES / "SDN.XML").read_bytes().replace(b"11/02/2026", b"11/09/2026")
    service = Service({"SDN.XML": newer}, failing=("ALT.CSV",))
    monkeypatch.setattr(ofac, "TRANSPORT", service)
    with pytest.raises(source.ListsFailed, match=r"ALT\.CSV: answered with status 503"):
        source.keep_today()
    assert service.asked.count(f"{ofac.FILE_STORE} ALT.CSV") == 2
    assert source.newest(store) == held
    assert source.answering().publication == held.publication
    service.asked.clear()
    # The day is recorded as asked: the tick asks again tomorrow, not today.
    assert source.keep_today() == {"asked": 0, "held": held.publication}
    assert service.asked == []


def test_a_redirect_anywhere_but_the_file_store_is_refused() -> None:
    class Elsewhere(httpx.BaseTransport):
        def handle_request(self, request: httpx.Request) -> httpx.Response:
            return httpx.Response(302, headers={"Location": "https://files.invalid/SDN.XML"})

    with pytest.raises(ofac.ServiceFailed, match=r"did not answer \(Refused\)"):
        ofac.dates(Elsewhere())


def test_the_tick_job_downloads_once_a_day(
    live: None, store: LocalStore, monkeypatch: pytest.MonkeyPatch, db: Any
) -> None:
    from app.models import Organisation
    from sqlalchemy import select

    organisation = db.scalars(select(Organisation)).first()
    service = Service()
    monkeypatch.setattr(ofac, "TRANSPORT", service)
    first = source.keep_lists(db, organisation, date(2026, 11, 30))
    assert first["asked"] == 1 and first["outcome"] == "downloaded"
    assert first["held"].startswith(PUBLICATION_LISTS + "-")
    service.asked.clear()
    assert source.keep_lists(db, organisation, date(2026, 12, 1))["asked"] == 0
    assert service.asked == []


# -- review round: the comparison ------------------------------------------------------------


def _answer(names: source.Names) -> source.Answering:
    return source.Answering(ofac.NAME, "1", False, "invented", names, {})


def test_one_entry_close_through_two_of_its_names_is_one_possible_match() -> None:
    found = source.compare([("Velmora Tide Shipping Co", None)], _answer(_names()))
    [match] = found.matches  # its a.k.a. reads 100% alike, its own name 89%
    assert match["entry"]["number"] == 990001 and match["entry"]["closeness"] == 1
    assert (match["entry"]["matched"], match["entry"]["matched_as"]) == (
        "VELMORA TIDE SHIPPING",
        "a.k.a.",
    )


def test_on_a_tie_the_entrys_own_name_is_the_one_that_matched() -> None:
    about = {"name": "ZZ INVENTED HOLDINGS", "list": "sdn", "number": 1}
    names = source.Names(
        [
            source.Listed("zz invented holdings", "ZZ INVENTED HOLDINGS", 0, about),
            source.Listed("zz invented holdings", "ZZ INVENTED HOLDINGS", 1, about, "a.k.a."),
        ]
    )
    [match] = source.compare([("ZZ Invented Holdings", None)], _answer(names)).matches
    assert match["entry"]["matched_as"] is None


def test_accented_letters_are_folded_not_deleted() -> None:
    assert source.normalise("Société Générale d'Électricité") == "societe generale d electricite"
    about = {"name": "SOCIETE ZZ OUVRIERE", "list": "sdn", "number": 2}
    names = source.Names([source.Listed(source.normalise("SOCIETE ZZ OUVRIERE"), "x", 0, about)])
    assert len(source.compare([("Société ZZ Ouvrière", None)], _answer(names)).matches) == 1


def test_a_name_of_nothing_but_legal_forms_is_compared_with_them_kept() -> None:
    assert source.normalise("The Company Ltd") == "the company ltd"
    about = {"name": "THE COMPANY LTD.", "list": "sdn", "number": 3}
    names = source.Names([source.Listed(source.normalise("THE COMPANY LTD."), "x", 0, about)])
    found = source.compare([("The Company Ltd", None)], _answer(names))
    assert len(found.matches) == 1 and found.not_compared == []


def test_a_name_with_no_latin_letter_or_digit_is_named_as_not_compared() -> None:
    found = source.compare([("Общество", None), ("Velmora Freight", None)], _answer(_names()))
    assert found.not_compared == ["Общество"] and found.matches == []


# -- review round: the copy ------------------------------------------------------------------


def test_an_older_publication_is_never_numbered_the_newest(store: LocalStore) -> None:
    later = keep(marked("later"), fixture_dates(sdn=date(2026, 11, 9)), store)
    assert source.register(fixture_files(), fixture_dates(), store) == ("older", later)
    assert source.newest(store) == later


def test_a_fresh_head_with_stale_files_held_before_is_not_numbered(store: LocalStore) -> None:
    keep(fixture_files(), fixture_dates(), store)
    later = keep(marked("later"), fixture_dates(sdn=date(2026, 11, 9)), store)
    # The head says a later day; the file store still hands out the first content.
    stale = source.register(fixture_files(), fixture_dates(sdn=date(2026, 11, 16)), store)
    assert stale == ("older", later)
    assert source.newest(store) == later


def test_a_keeper_that_scanned_before_others_registered_does_not_number_again(
    store: LocalStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = keep(fixture_files(), fixture_dates(), store)
    second = keep(marked("second"), fixture_dates(sdn=date(2026, 11, 9)), store)
    third = keep(marked("third"), fixture_dates(sdn=date(2026, 11, 16)), store)
    # A keeper that scanned when only the first was held, with content of its own: it
    # never walks on past numbers taken since.
    registered = source._registered
    monkeypatch.setattr(source, "_registered", lambda store: [first])
    with pytest.raises(source.Moved):
        source.register(marked("fourth"), fixture_dates(sdn=date(2026, 11, 16)), store)
    monkeypatch.setattr(source, "_registered", registered)
    assert [h.number for h in source._registered(store)] == [1, 2, 3]
    assert (second.number, third.number) == (2, 3)


def test_two_keepers_claiming_one_number_for_one_content_leave_one_record(
    store: LocalStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    files, dated = marked("both"), fixture_dates()
    registered = source._registered
    monkeypatch.setattr(source, "_registered", lambda store: [])  # both scanned an empty store
    first = source.register(files, dated, store)
    second = source.register(files, dated, store)
    assert first == second and first[0] == "downloaded"
    monkeypatch.setattr(source, "_registered", registered)
    assert len(source._registered(store)) == 1


def test_a_failure_between_the_files_and_the_record_registers_nothing(
    store: LocalStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = store.put

    def put(key: str, data: bytes, content_type: str) -> None:
        if "/held/" in key:
            raise OSError("the process stopped here")
        real(key, data, content_type)

    monkeypatch.setattr(store, "put", put)
    with pytest.raises(OSError):
        source.refresh(store, Service())
    assert source.newest(store) is None
    monkeypatch.setattr(store, "put", real)
    outcome, held = source.refresh(store, Service())  # the next run registers it
    assert outcome == "downloaded" and held is not None and held.number == 1


def test_an_impossible_date_at_the_head_of_an_export_is_unreadable() -> None:
    head = (FIXTURES / "SDN.XML").read_bytes().replace(b"11/02/2026", b"13/45/2026")
    with pytest.raises(ofac.Unreadable, match=r"SDN\.XML: the publication date"):
        ofac.dated(head, "SDN.XML")


def test_any_failure_of_the_daily_download_marks_the_day(
    live: None, store: LocalStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("something nobody foresaw")

    monkeypatch.setattr(source, "refresh", broken)
    with pytest.raises(source.ListsFailed, match="something nobody foresaw"):
        source.keep_today()
    assert source.keep_today() == {"asked": 0, "held": None}  # not asked again today


def test_the_names_of_a_publication_are_read_once_however_many_threads_ask(
    live: None, store: LocalStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    import time
    from concurrent.futures import ThreadPoolExecutor

    held = keep(fixture_files(), fixture_dates(), store)
    source.forget()
    reads: list[str] = []
    real = ofac.read

    def slow(*args: Any) -> Any:
        reads.append("read")
        time.sleep(0.3)  # every thread reaches the loader while the first is in it
        return real(*args)

    monkeypatch.setattr(ofac, "read", slow)
    with ThreadPoolExecutor(4) as pool:
        loaded = list(pool.map(lambda _: source._held_names(held), range(8)))
    assert reads == ["read"] and all(n is loaded[0] for n in loaded)


def test_a_reader_of_names_already_built_does_not_wait_on_a_build(
    live: None, store: LocalStore
) -> None:
    import threading

    held = keep(fixture_files(), fixture_dates(), store)
    source._held_names(held)
    got: list[Any] = []
    with source._names_lock:  # another publication being built
        reader = threading.Thread(target=lambda: got.append(source._held_names(held)))
        reader.start()
        reader.join(timeout=2)
        assert got, "the reader waited behind the build"


def test_a_download_warms_the_names_before_any_screening(store: LocalStore) -> None:
    _, held = source.refresh(store, Service())
    assert held is not None and held.publication in source._names_loaded


def test_a_stored_copy_that_reads_back_otherwise_is_never_numbered(store: LocalStore) -> None:
    files, dated = fixture_files(), fixture_dates()
    sha256 = source.digest(files)
    store.put(source._file_key(sha256, "SDN.CSV"), files["SDN.CSV"][:40], "text/csv")
    with pytest.raises(ofac.Unreadable, match="is not what was downloaded"):
        source.register(files, dated, store)
    assert source.newest(store) is None


def test_the_tick_job_says_when_an_older_publication_came_back(
    live: None, store: LocalStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    newer = (FIXTURES / "SDN.XML").read_bytes().replace(b"11/02/2026", b"11/09/2026")
    source.refresh(store, Service({"SDN.XML": newer, "SDN.CSV": marked("later")["SDN.CSV"]}))
    monkeypatch.setattr(ofac, "TRANSPORT", Service())
    assert source.keep_today()["outcome"] == "older"


class Publishing(Service):
    """OFAC's service while another keeper registers a newer publication: each time this
    keeper downloads SDN.CSV, the other registers new content, and OFAC then serves that
    content, or with `ahead`, content newer still that no keeper has. `times` says how
    often that happens."""

    def __init__(self, store: LocalStore, first: bytes, times: int, ahead: bool = False) -> None:
        super().__init__({"SDN.CSV": first})
        self.store, self.times, self.ahead, self.published = store, times, ahead, 0

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        answer = super().handle_request(request)
        if (
            request.url.host == ofac.FILE_STORE
            and request.url.path.endswith("SDN.CSV")
            and self.published < self.times
        ):
            self.published += 1
            files = marked(f"published meanwhile {self.published}")
            source.register(files, fixture_dates(), self.store)
            served = marked(f"served {self.published}") if self.ahead else files
            self.files["SDN.CSV"] = served["SDN.CSV"]
        return answer


def test_a_keeper_that_downloaded_before_another_registered_does_not_number_its_own(
    store: LocalStore,
) -> None:
    keep(fixture_files(), fixture_dates(), store)
    service = Publishing(store, marked("downloaded first")["SDN.CSV"], times=1)
    outcome, held = source.refresh(store, service)
    # Fetched again: the newest content, registered by the other keeper, is what it holds.
    assert outcome == "held" and held is not None and held.number == 2
    assert held.sha256 == source.digest(marked("published meanwhile 1"))
    assert [h.number for h in source._registered(store)] == [1, 2]


def test_a_register_that_keeps_moving_fails_the_day(
    live: None, store: LocalStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    keep(fixture_files(), fixture_dates(), store)
    service = Publishing(store, marked("downloaded first")["SDN.CSV"], times=ofac.TRIES, ahead=True)
    monkeypatch.setattr(ofac, "TRANSPORT", service)
    with pytest.raises(source.ListsFailed, match="moved while they were downloaded"):
        source.keep_today()
    assert source.keep_today()["asked"] == 0  # the day is marked
    assert len(source._registered(store)) == 1 + ofac.TRIES  # only the other keeper's
