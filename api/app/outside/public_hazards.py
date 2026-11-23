"""Hazard grades from public sources: the connector `public-hazards` (depth contract
section 16, lane `m5k-hazards`).

The only code that calls these services. For each premises with a complete address:

1. The Census Bureau's geocoder finds the address (H3). Exactly one match is found; no
   match, or more than one, leaves the premises ungraded with the reason.
2. FEMA's National Risk Index gives the ratings of the census tract the matched point
   lies in (H5). The expected annual loss rating of seven of its hazards becomes a grade
   (H6, H7, H8); every rating the Index gave is kept in the answer.
3. FEMA's flood hazard layer, the US Geological Survey's elevation point query and its
   seismic design values give the three findings (H10), worded by code here.

This module touches no database: it takes addresses and returns the answer as data, so
the caller holds no session while a service is awaited (H12). `app.outside.location_grades`
stores the answer. What leaves the workbench (H13): the address goes to the Census Bureau,
the matched coordinates to the other four; the request names a fixed client and carries
no contact detail, no insured's name, no reference and no person.

Each service is asked once more when it does not answer, answers with an error, or
answers empty (H11, H14). A geocoder or Index that still fails is `failed` for the whole
answer; a findings service that fails leaves its finding out and is named.

`make hazards-check` runs `main` here: it asks each service once about a public landmark
and prints what came back (`--record DIR` saves the raw answers, for the test fixtures).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import httpx

from app.enums import Grade, GradeSubject

NAME = "public-hazards"
VERSION = "1"
# A fixed client, no contact detail (H13).
USER_AGENT = "uw-workbench-public-hazards/1"
TIMEOUT_SECONDS = 10.0  # each call (H14)
TRIES = 2  # one more try after a failure (H11)
PARALLEL_PREMISES = 4  # premises asked about at once
# The whole answer stops here, well inside the topic's `Working` (`app.property.grades`):
# a premises not reached by then fails the answer, named, and nothing is made up.
DEADLINE_SECONDS = 300.0
REASON_LENGTH = 200  # a service's own error message is cut to this in the answer

GEOCODER = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress"
INDEX = (
    "https://services.arcgis.com/XG15cJAlne2vxtgt/arcgis/rest/services/"
    "National_Risk_Index_Census_Tracts/FeatureServer/0/query"
)
FLOOD = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/28/query"
ELEVATION = "https://epqs.nationalmap.gov/v1/json"
# Where `/ws/designmaps/asce7-22.json` now redirects to (seen 22 November 2026).
SEISMIC = "https://earthquake.usgs.gov/ws/building-codes/asce7-22/calculate"
HOSTS = frozenset(httpx.URL(u).host for u in (GEOCODER, INDEX, FLOOD, ELEVATION, SEISMIC))

# The five services by the key the answer names them with, and their words for a person.
SERVICES: dict[str, str] = {
    "geocoder": "the Census Bureau's geocoder",
    "index": "FEMA's National Risk Index",
    "flood_zone": "FEMA's National Flood Hazard Layer",
    "elevation": "the US Geological Survey's elevation point query",
    "seismic_design": "the US Geological Survey's seismic design values",
    "public_sources": "the public sources",  # asking stopped before any answered
}
FINDING_KINDS = ("flood_zone", "elevation", "seismic_design")

# Which of the Index's hazards feeds which grade (H6). Flood is inland flooding: the
# current release has no riverine flooding (the owner, 23 November 2026). The Index's
# other hazards stay in the answer and feed no grade.
HAZARD_CODES: dict[GradeSubject, str] = {
    GradeSubject.FLOOD: "IFLD",
    GradeSubject.HAIL: "HAIL",
    GradeSubject.LIGHTNING: "LTNG",
    GradeSubject.TORNADO: "TRND",
    GradeSubject.STORM_SURGE: "CFLD",
    GradeSubject.EARTHQUAKE: "ERQK",
    GradeSubject.WILDFIRE: "WFIR",
}
# The rating read: the expected annual loss rating (H7), not the risk rating.
RATING_FIELD = "EALR"
# The Index's words that are a grade (H8). "Not Applicable" is the Index saying the hazard
# does not occur there: very low, shown as "does not apply here".
NOT_APPLICABLE = "Not Applicable"
RATINGS: dict[str, Grade] = {
    "Very Low": Grade.VERY_LOW,
    "Relatively Low": Grade.LOW,
    "Relatively Moderate": Grade.MODERATE,
    "Relatively High": Grade.HIGH,
    "Very High": Grade.VERY_HIGH,
    NOT_APPLICABLE: Grade.VERY_LOW,
}
# Every other word is unknown, with no grade stored: "Insufficient Data" and "No Rating"
# (H8); "No Expected Annual Losses", which is what the expected annual loss rating says
# where the risk rating says "No Rating" (FEMA's technical documentation, table 2); and
# any word a later release brings.


def grade_of(rating: object) -> Grade | None:
    """The grade an Index rating gives, or None for unknown."""
    return RATINGS.get(rating) if isinstance(rating, str) else None


# -- the address asked about ------------------------------------------------------------------


@dataclass(frozen=True)
class Premises:
    number: int
    street: str
    city: str
    state: str
    postal_code: str

    def complete(self) -> bool:
        parts = (self.street, self.city, self.state, self.postal_code)
        return all(str(p or "").strip() for p in parts)

    def one_line(self) -> str:
        street, city = self.street.strip(), self.city.strip()
        return f"{street}, {city}, {self.state.strip()} {self.postal_code.strip()}"


# -- asking, with one more try -----------------------------------------------------------------


class ServiceFailed(Exception):
    def __init__(self, service: str, reason: str) -> None:
        super().__init__(f"{service}: {reason}")
        self.service = service
        self.reason = reason


Transport = httpx.BaseTransport | None
# A test installs a transport that replays recorded answers; None is the network.
TRANSPORT: Transport = None


class Refused(httpx.RequestError):
    """A request to a host that is not one of the five services, or not over https."""


def _only_the_services(request: httpx.Request) -> None:
    """What leaves the workbench goes to the five services and nowhere else (H13), a
    redirect included: the seismic service already answers through one."""
    if request.url.scheme != "https" or request.url.host not in HOSTS:
        raise Refused(f"not one of the public services: {request.url.host}", request=request)


def _client(transport: Transport) -> httpx.Client:
    return httpx.Client(
        timeout=TIMEOUT_SECONDS,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        follow_redirects=True,
        event_hooks={"request": [_only_the_services]},
        transport=transport if transport is not None else TRANSPORT,
    )


Check = Callable[[dict[str, Any]], bool]


def _get(
    client: httpx.Client, service: str, url: str, params: dict[str, str], holds: Check
) -> dict[str, Any]:
    """The service's answer as JSON. A failure to connect, a status other than success,
    an empty body, an answer that is not JSON, an ArcGIS error or an answer without what
    was asked for (`holds`) is asked once more."""
    reason = "no answer"
    for _ in range(TRIES):
        try:
            response = client.get(url, params=params)
        except httpx.HTTPError as exc:
            reason = f"did not answer ({type(exc).__name__})"
            continue
        if response.status_code != 200:
            reason = f"answered with status {response.status_code}"
            continue
        if not response.content.strip():
            reason = "answered empty"
            continue
        try:
            body = response.json()
        except ValueError:
            reason = "answered with something other than JSON"
            continue
        if not isinstance(body, dict):
            reason = "answered with something other than an object"
            continue
        if "error" in body:
            message = body["error"].get("message") if isinstance(body["error"], dict) else None
            reason = f"answered with an error ({str(message or 'no message')[:REASON_LENGTH]})"
            continue
        if not holds(body):
            reason = "answered without what was asked for"
            continue
        return body
    raise ServiceFailed(service, reason)


# -- the five services -------------------------------------------------------------------------


def _geocode(client: httpx.Client, premises: Premises) -> list[dict[str, Any]]:
    body = _get(
        client,
        "geocoder",
        GEOCODER,
        {"address": premises.one_line(), "benchmark": "Public_AR_Current", "format": "json"},
        lambda b: (
            isinstance(b.get("result"), dict)
            and isinstance(b["result"].get("addressMatches"), list)
        ),
    )
    try:
        matches = body["result"]["addressMatches"]
        return [
            {
                "address": str(m["matchedAddress"]),
                "latitude": float(m["coordinates"]["y"]),
                "longitude": float(m["coordinates"]["x"]),
            }
            for m in matches
        ]
    except (KeyError, TypeError, ValueError) as exc:
        raise ServiceFailed("geocoder", f"answered in a shape not expected ({exc!r})") from None


def _point(latitude: float, longitude: float) -> dict[str, str]:
    return {
        "geometry": f"{longitude},{latitude}",
        "geometryType": "esriGeometryPoint",
        "inSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
        "returnGeometry": "false",
        "f": "json",
    }


def _has_features(body: dict[str, Any]) -> bool:
    return isinstance(body.get("features"), list)


def _features(body: dict[str, Any], service: str) -> list[dict[str, Any]]:
    features = body.get("features")
    if not isinstance(features, list):
        raise ServiceFailed(service, "answered with no list of features")
    return [
        f["attributes"]
        for f in features
        if isinstance(f, dict) and isinstance(f.get("attributes"), dict)
    ]


def _index(client: httpx.Client, latitude: float, longitude: float) -> list[dict[str, Any]]:
    """Each tract's attributes at the point: none where the Index has no tract, two or
    more on a tract boundary. All its fields are asked for: it refuses a list naming a
    field an earlier release had."""
    body = _get(
        client, "index", INDEX, {**_point(latitude, longitude), "outFields": "*"}, _has_features
    )
    found: dict[object, dict[str, Any]] = {}
    for tract in _features(body, "index"):
        found.setdefault(tract.get("TRACTFIPS") or len(found), tract)
    return list(found.values())


FLOOD_FIELDS = ("FLD_ZONE", "ZONE_SUBTY", "SFHA_TF", "STATIC_BFE", "DEPTH", "V_DATUM", "DFIRM_ID")


def _flood_zone(client: httpx.Client, latitude: float, longitude: float) -> dict[str, Any]:
    body = _get(
        client,
        "flood_zone",
        FLOOD,
        {**_point(latitude, longitude), "outFields": ",".join(FLOOD_FIELDS)},
        _has_features,
    )
    zones = _features(body, "flood_zone")
    # No polygon at the point: FEMA has not mapped it. Never read as minimal (H10).
    if not zones:
        return {"mapped": False}
    # Where zones meet at the point, the more severe is read and every zone is kept (the
    # owner, 23 November 2026).
    read = max(zones, key=_zone_severity)  # the first of the most severe
    met = sorted({str(z.get("FLD_ZONE") or "").strip() for z in zones} - {""})
    return {"mapped": True, **read, **({"zones_here": met} if len(met) > 1 else {})}


def _zone_severity(zone: dict[str, Any]) -> int:
    """Coastal high hazard, then the other special flood hazard areas, then undetermined
    (D), then the 0.2 percent annual chance area, then the rest."""
    name = str(zone.get("FLD_ZONE") or "").strip().upper()
    subtype = str(zone.get("ZONE_SUBTY") or "").upper()
    if name.startswith("V"):
        return 5
    if zone.get("SFHA_TF") == "T" or name.startswith("A"):
        return 4
    if name == "D":
        return 3
    if name == "X" and "0.2" in subtype:
        return 2
    return 1 if name == "X" else 0


def _elevation(client: httpx.Client, latitude: float, longitude: float) -> dict[str, Any]:
    body = _get(
        client,
        "elevation",
        ELEVATION,
        {
            "x": str(longitude),
            "y": str(latitude),
            "wkid": "4326",
            "units": "Feet",
            "includeDate": "false",
        },
        lambda b: "value" in b,
    )
    return {"value": body["value"], "units": "Feet", "resolution": body.get("resolution")}


SEISMIC_FIELDS = ("sds", "sd1", "sdc", "ss", "s1", "sms", "sm1", "pgam", "tl")


def _seismic(client: httpx.Client, latitude: float, longitude: float) -> dict[str, Any]:
    body = _get(
        client,
        "seismic_design",
        SEISMIC,
        {
            "latitude": str(latitude),
            "longitude": str(longitude),
            "riskCategory": "II",
            "siteClass": "Default",
            "title": "workbench",
        },
        lambda b: (
            isinstance(b.get("response"), dict) and isinstance(b["response"].get("data"), dict)
        ),
    )
    data = body["response"]["data"]
    request = body.get("request")
    reference = request.get("referenceDocument") if isinstance(request, dict) else None
    return {
        **{key: data.get(key) for key in SEISMIC_FIELDS},
        "risk_category": "II",
        "site_class": "Default",
        "reference_document": reference or "ASCE7-22",
    }


_FINDING_ASKERS: dict[str, Callable[[httpx.Client, float, float], dict[str, Any]]] = {
    "flood_zone": _flood_zone,
    "elevation": _elevation,
    "seismic_design": _seismic,
}


# -- one premises -------------------------------------------------------------------------------


def _ratings(tract: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Every hazard's two ratings, as the Index gave them, by its code."""
    out: dict[str, dict[str, Any]] = {}
    for field, value in tract.items():
        code, _, kind = str(field).partition("_")
        if kind in ("EALR", "RISKR"):
            out.setdefault(code, {})[kind] = value
    return dict(sorted(out.items()))


GRADE_ORDER: tuple[Grade, ...] = (
    Grade.VERY_LOW,
    Grade.LOW,
    Grade.MODERATE,
    Grade.HIGH,
    Grade.VERY_HIGH,
)


def _grade(entry: dict[str, Any], tracts: list[dict[str, dict[str, Any]]]) -> None:
    """Each hazard's grade from the tract's rating. On a tract boundary, the higher of
    the tracts' grades (the owner, 23 November 2026); unknown if any tract gives none, so
    a grade is never lower than a tract at the point might be."""
    grades: dict[str, str] = {}
    unknown: dict[str, str] = {}
    does_not_apply: list[str] = []
    boundary = len(tracts) > 1
    for subject, code in HAZARD_CODES.items():
        ratings = [ratings.get(code, {}).get(RATING_FIELD) for ratings in tracts]
        found = [grade_of(r) for r in ratings]
        missing = [r for r, g in zip(ratings, found, strict=True) if g is None]
        if missing:
            words = str(missing[0]) if missing[0] is not None else "not in the Index"
            unknown[str(subject)] = f"{words}, in one of the tracts here" if boundary else words
            continue
        grade = max((g for g in found if g is not None), key=GRADE_ORDER.index)
        grades[str(subject)] = str(grade)
        if all(r == NOT_APPLICABLE for r in ratings):
            does_not_apply.append(str(subject))
    entry["grades"] = grades
    entry["unknown"] = unknown
    entry["does_not_apply"] = does_not_apply


TIME_LIMIT = "stopped at the time limit before it was asked"


def _late(deadline: float) -> bool:
    return time.monotonic() > deadline


def ask_one(client: httpx.Client, premises: Premises, deadline: float) -> dict[str, Any]:
    """What the services answered for one premises. Anything that goes wrong is in the
    answer, named: an answer in a shape not expected fails the premises, never the rest."""
    entry: dict[str, Any] = {**asdict(premises), "grades": {}}
    try:
        _ask_one(client, premises, deadline, entry)
    except Exception as exc:
        entry["grades"] = {}
        entry["failed"] = {
            "service": "public_sources",
            "reason": f"answered in a shape not expected ({type(exc).__name__})",
        }
    return entry


def _ask_one(
    client: httpx.Client, premises: Premises, deadline: float, entry: dict[str, Any]
) -> None:
    if not premises.complete():
        entry["not_graded"] = "address incomplete"
        return
    if _late(deadline):
        entry["failed"] = {"service": "geocoder", "reason": TIME_LIMIT}
        return
    try:
        matches = _geocode(client, premises)
    except ServiceFailed as exc:
        entry["failed"] = {"service": exc.service, "reason": exc.reason}
        return
    if not matches:
        entry["not_graded"] = "address not found"
        return
    if len(matches) > 1:
        entry["not_graded"] = "address matched more than one place"
        entry["matches"] = [m["address"] for m in matches]
        return
    matched = matches[0]
    entry["matched"] = matched
    lat, lon = matched["latitude"], matched["longitude"]
    if _late(deadline):
        entry["failed"] = {"service": "index", "reason": TIME_LIMIT}
        return
    try:
        tracts = _index(client, lat, lon)
    except ServiceFailed as exc:
        entry["failed"] = {"service": exc.service, "reason": exc.reason}
        return
    if not tracts:
        entry["not_graded"] = "no census tract in the National Risk Index at the matched point"
    else:
        ratings = [_ratings(tract) for tract in tracts]
        about = [
            {
                "tract": tract.get("TRACTFIPS"),
                "county": tract.get("COUNTY"),
                "state": tract.get("STATEABBRV"),
                "release": tract.get("NRI_VER"),
            }
            for tract in tracts
        ]
        entry["tract"] = about[0]
        entry["ratings"] = ratings[0]
        if len(tracts) > 1:
            # Every tract's ratings are kept; the grade is the higher (`_grade`).
            entry["tracts_here"] = [
                {**a, "ratings": r} for a, r in zip(about, ratings, strict=True)
            ]
        _grade(entry, ratings)
    findings: dict[str, Any] = {}
    failed: list[dict[str, str]] = []
    for kind, asker in _FINDING_ASKERS.items():
        if _late(deadline):
            failed.append({"service": kind, "reason": TIME_LIMIT})
            continue
        try:
            findings[kind] = asker(client, lat, lon)
        except ServiceFailed as exc:
            failed.append({"service": exc.service, "reason": exc.reason})
    entry["findings"] = findings
    if failed:
        entry["findings_failed"] = failed


# -- the whole submission ----------------------------------------------------------------------


def ask(
    premises: list[Premises],
    transport: Transport = None,
    deadline_seconds: float = DEADLINE_SECONDS,
) -> dict[str, Any]:
    """Ask the services about every premises. Never raises for a service: a failure is in
    the answer. `failed` lists the failures that fail the whole answer: the geocoder's or
    the Index's, or a premises not reached by the time limit."""
    deadline = time.monotonic() + deadline_seconds
    with _client(transport) as client, ThreadPoolExecutor(PARALLEL_PREMISES) as pool:
        entries = list(pool.map(lambda p: ask_one(client, p, deadline), premises))
    entries.sort(key=lambda e: e["number"])
    return {
        "connector": NAME,
        "connector_version": VERSION,
        "rating_read": f"expected annual loss rating (_{RATING_FIELD})",
        "locations": entries,
        "failed": [{"premises": e["number"], **e["failed"]} for e in entries if e.get("failed")],
    }


def found(entry: dict[str, Any]) -> bool:
    """Whether the geocoder found the premises at exactly one place."""
    return bool(entry.get("matched"))


# -- the findings, worded by code (H10) -------------------------------------------------------


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _figure(value: object) -> str:
    number = _number(value)
    return "unknown" if number is None else f"{number:g}"


def finding_words(kind: str, values: dict[str, Any]) -> str:
    """The sentence a person reads, from the values as received."""
    if kind == "flood_zone":
        if not values.get("mapped"):
            return "No flood zone mapped here"
        zone = str(values.get("FLD_ZONE") or "").strip()
        subtype = str(values.get("ZONE_SUBTY") or "").strip().lower()
        if zone and " " not in zone:
            words = f"Flood zone {zone}"
        else:  # "AREA NOT INCLUDED", "OPEN WATER": FEMA's words, not a zone
            words = f"Flood map: {zone.lower() or 'no zone given'}"
        if subtype:
            words += f" ({subtype})"
        sfha = values.get("SFHA_TF")
        if sfha == "T":
            words += ", a special flood hazard area"
        elif sfha == "F":
            words += ", not a special flood hazard area"
        bfe = _number(values.get("STATIC_BFE"))
        if bfe is not None and bfe > -9000:
            words += f", base flood elevation {bfe:g} ft"
        met = values.get("zones_here") or []
        if len(met) > 1:
            words += (
                f"; zones {', '.join(met[:-1])} and {met[-1]} meet here, the more severe is read"
            )
        return words
    if kind == "elevation":
        value = _number(values.get("value"))
        if value is None or value <= -100000:
            return "No ground elevation at this point"
        # One decimal: near or below sea level a whole foot would hide the sign.
        return f"Ground elevation {value:,.1f} ft"
    if kind == "seismic_design":
        sds, sd1 = _figure(values.get("sds")), _figure(values.get("sd1"))
        words = f"Seismic design values SDS {sds}, SD1 {sd1}"
        if values.get("sdc"):
            words += f", seismic design category {values['sdc']}"
        return words + " (risk category II, default site class)"
    raise ValueError(f"not a finding of this source: {kind}")


SOURCE_REFERENCES: dict[str, str] = {
    "flood_zone": "FEMA National Flood Hazard Layer, flood hazard zones",
    "elevation": "USGS Elevation Point Query Service",
    "seismic_design": "USGS seismic design values, ASCE 7-22",
}


# -- make hazards-check ------------------------------------------------------------------------

# A public landmark, never an address from a submission.
LANDMARK = Premises(1, "1600 Pennsylvania Ave NW", "Washington", "DC", "20500")


class _Recorder(httpx.BaseTransport):
    """Saves each raw answer under the service's name, for the test fixtures."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._inner = httpx.HTTPTransport()

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        response = self._inner.handle_request(request)
        response.read()
        name = _service_of(request.url)
        if name and response.status_code == 200 and response.content.strip():
            (self._folder / f"{name}.json").write_bytes(response.content)
        return response


def _service_of(url: httpx.URL) -> str | None:
    for name, address in (
        ("geocoder", GEOCODER),
        ("index", INDEX),
        ("flood_zone", FLOOD),
        ("elevation", ELEVATION),
        ("seismic_design", SEISMIC),
    ):
        known = httpx.URL(address)
        if url.host == known.host and url.path == known.path:
            return name
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ask each public hazard service once.")
    parser.add_argument("--address", help="street, city, state ZIP of a public landmark")
    parser.add_argument("--record", type=Path, help="save each raw answer in this folder")
    args = parser.parse_args(argv)
    premises = LANDMARK
    if args.address:
        parts = [p.strip() for p in args.address.rsplit(",", 2)]
        if len(parts) != 3:
            parser.error('the address is "street, city, STATE ZIP"')
        street, city, rest = parts
        state, _, postal = rest.partition(" ")
        premises = Premises(1, street, city, state, postal.strip())
    transport: Transport = None
    if args.record:
        args.record.mkdir(parents=True, exist_ok=True)
        transport = _Recorder(args.record)
    print(f"Asking about {premises.one_line()} (a public landmark)\n")
    answer = ask([premises], transport)
    entry = answer["locations"][0]
    print(json.dumps(entry, indent=2, default=str))
    print()
    for service, words in SERVICES.items():
        if service == "public_sources":
            continue
        failures = [entry.get("failed") or {}, *entry.get("findings_failed", [])]
        failure = next((f for f in failures if f.get("service") == service), None)
        print(f"{words}: {'FAILED, ' + failure['reason'] if failure else 'answered'}")
    for kind, values in entry.get("findings", {}).items():
        print(f"  {finding_words(kind, values)}")
    if entry.get("grades") or entry.get("unknown"):
        print("  Grades: " + ", ".join(f"{k} {v}" for k, v in entry["grades"].items()))
        if entry.get("unknown"):
            print("  Unknown: " + ", ".join(f"{k} ({v})" for k, v in entry["unknown"].items()))
    return 1 if answer["failed"] or entry.get("findings_failed") or not found(entry) else 0


if __name__ == "__main__":
    sys.exit(main())
