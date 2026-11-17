"""A submission's industry type, from its insured's SIC code (contract P5, P6, P7).

The mapping belongs to an appetite-guide version: a new upload may move a code, and that
applies only once the version is approved. With no SIC code, or one the version does not
map, the industry type is missing and the submission needs information. The NAICS code
is never used in its place.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import ConfigKind, VersionStatus
from app.models import ConfigVersion, IndustryType, SicMapping, Submission

Missing = Literal["no_sic_code", "not_in_mapping", "no_appetite_version"]

MISSING_WORDS: dict[Missing, str] = {
    "no_sic_code": "No SIC code",
    "not_in_mapping": "SIC code not in the appetite guide's mapping",
    "no_appetite_version": "No approved appetite guide yet",
}


@dataclass(frozen=True)
class Industry:
    key: str
    name: str
    segment: str


def current_appetite_version(db: Session, organisation_id: uuid.UUID) -> ConfigVersion | None:
    found: ConfigVersion | None = db.scalar(
        select(ConfigVersion).where(
            ConfigVersion.organisation_id == organisation_id,
            ConfigVersion.kind == ConfigKind.APPETITE_RULES,
            ConfigVersion.status == VersionStatus.APPROVED,
        )
    )
    return found


def industry_of(
    db: Session, submission: Submission, version: ConfigVersion | None = None
) -> Industry | Missing:
    """The industry type under `version` (the current approved appetite version if none is
    given), or why there is none."""
    version = version or current_appetite_version(db, submission.organisation_id)
    if version is None:
        return "no_appetite_version"
    code = (submission.insured.sic_code or "").strip()
    if not code:
        return "no_sic_code"
    row = db.execute(
        select(IndustryType.key, IndustryType.name, IndustryType.segment)
        .join(
            SicMapping,
            (SicMapping.version_id == IndustryType.version_id)
            & (SicMapping.industry_type_key == IndustryType.key),
        )
        .where(SicMapping.version_id == version.id, SicMapping.sic_code == code)
    ).first()
    if row is None:
        return "not_in_mapping"
    return Industry(row.key, row.name, row.segment)
