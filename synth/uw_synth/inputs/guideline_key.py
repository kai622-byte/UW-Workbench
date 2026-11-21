"""The answer key to the invented underwriting guideline (`underwriting-guideline.xlsx`): how
each passage should be read, for the owner to confirm. Pure data.

Everything in the guideline is invented for the synthetic world: the passages, every
threshold and every figure, the states named, and the roles asked to sign. None of it comes
from a carrier's guideline and none of it is underwriting guidance. The letter of authority
beside it (`letter-of-authority.xlsx`) is invented in the same way.

The guideline's passages are prose, so what a passage should become cannot be read
mechanically from its cell. Each passage, keyed by its cell ("Synthetic Guideline!E5"; a
sheet's name holds at most 31 characters), is exactly one of:

- a rule: what it applies to, the line, up to four conditions (field, comparison, value) and
  an outcome that is only ever `decline` or `refer`, with the message a person sees; a
  `refer` names the role that signs off by its key, never by its title;
- an authority check: the line and the kind of authority whose figure, in the handler's own
  row of the letter of authority, the submission is compared with. It is not a rule: the
  figure differs from person to person and changes whenever a letter is reissued. An amount
  above the handler's figure is referred up `LINE_OF_REFERRAL` a step at a time, to the
  first person whose letter covers it, and that one person signs. The last step's letter
  says "No limit", a stated authority and not a missing figure, so the line always ends;
- a note "decided after rating": it rests on a premium, on a departure from the rating
  system's figure or on a credit, none of which the workbench holds or works out;
- a note that needs a person, with why no rule can decide it.

A gate is not weighed: neither outcome moves the score or the tier. A `decline` is not
final either: one person may write what the guideline says is not written, the holder of
the role `DECLINE_SET_ASIDE_BY`, alone and with the reason on the file (passage 8.8).

The rules file derived from this key waits for the contract step. Today the rules-file
loader and `derive.py` know `decline`, `flag`, `prefer`, `comment` and `recommend`, and not
`refer`, so nothing is derived from this key yet. Change a passage in the workbook and its
entry here together.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Condition = tuple[str, str, str | int]

# The line of referral, lowest first, by role key (the owner, 21 November 2026). An amount
# above the handler's letter goes up it a step at a time and stops at the first person whose
# letter covers it; one signature is enough. Everyone on it holds a letter. The last step's
# holds no limit, so the line always ends there. Only the last two roles change a letter,
# and never their own: each changes the other's.
LINE_OF_REFERRAL = (
    "underwriter",
    "underwriting_manager",
    "configuration_approver",
    "configuration_owner",
)
# Who may write a risk a `decline` reading says is not written: this role alone.
DECLINE_SET_ASIDE_BY = "configuration_owner"


@dataclass(frozen=True)
class Rule:
    applies_to: str
    line: str  # "" when the rule names no line
    conditions: tuple[Condition, ...]
    outcome: Literal["decline", "refer"]
    message: str
    role: str = ""  # for `refer`: the key of the role whose sign-off is needed


@dataclass(frozen=True)
class AuthorityCheck:
    line: str
    kind: Literal["max_liability_limit", "max_total_insured_value"]
    compares: str  # the field set against the figure in the handler's letter
    referred_up: tuple[str, ...] = LINE_OF_REFERRAL  # a step at a time; the first signs


@dataclass(frozen=True)
class AfterRating:
    rests_on: str  # what the passage needs that exists only once the submission is rated


@dataclass(frozen=True)
class NeedsPerson:
    why: str  # why no rule can decide it


Entry = Rule | AuthorityCheck | AfterRating | NeedsPerson

MANAGER = "underwriting_manager"
CUO = "configuration_owner"
HEAD = "configuration_approver"

_PRINCIPLE = "A principle for reading the guideline; it tests nothing on a submission."
_SHARE = "A share of the records; a rule fires on one record and cannot work out a proportion."

KEY: dict[str, Entry] = {
    # 1. How this guideline is read
    "Synthetic Guideline!E5": NeedsPerson(_PRINCIPLE),
    # 2. The account
    "Synthetic Guideline!E6": Rule(
        "submission",
        "",
        (("annual_revenue", "less_than", 1000000),),
        "decline",
        "Annual revenue under $1,000,000",
    ),
    "Synthetic Guideline!E7": Rule(
        "submission",
        "",
        (
            ("insured_state", "is_one_of", "AL, ID"),
            ("is_renewal", "equals", "no"),
        ),
        "decline",
        "New business for an insured in Alabama or Idaho",
    ),
    "Synthetic Guideline!E8": Rule(
        "submission",
        "",
        (("years_in_business", "less_than", 5),),
        "refer",
        "In business under five years",
        MANAGER,
    ),
    "Synthetic Guideline!E9": Rule(
        "submission",
        "",
        (("incurred_5y_total", "greater_than", 500000),),
        "refer",
        "More than $500,000 incurred in five years across all lines",
        MANAGER,
    ),
    "Synthetic Guideline!E10": Rule(
        "submission",
        "",
        (("incurred_5y_total", "greater_than", 1000000),),
        "refer",
        "More than $1,000,000 incurred in five years across all lines",
        CUO,
    ),
    "Synthetic Guideline!E11": Rule(
        "claim",
        "",
        (("incurred", "greater_than", 250000),),
        "refer",
        "A claim with more than $250,000 incurred",
        MANAGER,
    ),
    "Synthetic Guideline!E12": Rule(
        "claim",
        "",
        (
            ("status", "is_one_of", "open, reopened"),
            ("reserved", "greater_than", 100000),
        ),
        "refer",
        "An open claim with more than $100,000 reserved",
        MANAGER,
    ),
    "Synthetic Guideline!E13": NeedsPerson(
        "Counts the claims that meet a condition; a rule fires on any one record and cannot "
        "count them."
    ),
    "Synthetic Guideline!E14": NeedsPerson(
        "Rests on the premiums of earlier policy years, which the workbench does not hold."
    ),
    "Synthetic Guideline!E15": NeedsPerson(
        "No field holds a bankruptcy or an earlier carrier's cancellation; a person reads the "
        "application and asks."
    ),
    "Synthetic Guideline!E16": Rule(
        "submission",
        "",
        (("named_insured_count", "greater_than", 12),),
        "refer",
        "More than twelve named insureds",
        MANAGER,
    ),
    # 3. General liability
    "Synthetic Guideline!E17": Rule(
        "line",
        "general_liability",
        (("claims_5y_count", "greater_than", 7),),
        "refer",
        "Eight or more general liability claims in five years",
        MANAGER,
    ),
    "Synthetic Guideline!E18": Rule(
        "line",
        "general_liability",
        (("claims_5y_count", "greater_than", 12),),
        "decline",
        "Thirteen or more general liability claims in five years",
    ),
    "Synthetic Guideline!E19": Rule(
        "line",
        "general_liability",
        (
            ("industry_segment", "equals", "Construction"),
            ("governing_state", "equals", "NY"),
        ),
        "refer",
        "Construction with general liability governed by New York",
        CUO,
    ),
    "Synthetic Guideline!E20": Rule(
        "exposure",
        "general_liability",
        (
            ("measure", "equals", "subcontracted_cost"),
            ("amount", "greater_than", 3000000),
        ),
        "refer",
        "More than $3,000,000 of subcontracted work",
        MANAGER,
    ),
    "Synthetic Guideline!E21": NeedsPerson(
        "Compares two fields of the line, the general aggregate and the limit requested; a "
        "condition tests one field against a fixed value."
    ),
    # 4. Auto
    "Synthetic Guideline!E22": Rule(
        "vehicle_group",
        "commercial_auto",
        (
            ("vehicle_type", "equals", "public"),
            ("radius", "equals", "long_distance"),
        ),
        "decline",
        "Passenger-carrying vehicles on long distance",
    ),
    "Synthetic Guideline!E23": Rule(
        "vehicle_group",
        "commercial_auto",
        (
            ("vehicle_type", "equals", "public"),
            ("radius", "is_one_of", "local, intermediate"),
        ),
        "refer",
        "Passenger-carrying vehicles on local or intermediate runs",
        CUO,
    ),
    "Synthetic Guideline!E24": Rule(
        "vehicle_group",
        "commercial_auto",
        (("truck_size", "equals", "extra_heavy"),),
        "refer",
        "Extra-heavy trucks",
        MANAGER,
    ),
    "Synthetic Guideline!E25": Rule(
        "vehicle_group",
        "commercial_auto",
        (
            ("unit", "equals", "tractor"),
            ("radius", "equals", "long_distance"),
        ),
        "decline",
        "Tractors on long distance",
    ),
    "Synthetic Guideline!E26": NeedsPerson(
        "Compares a vehicle group's garaging state with the line's governing state: two "
        "fields, on two records."
    ),
    "Synthetic Guideline!E27": NeedsPerson(_SHARE),
    # 5. Workers compensation
    "Synthetic Guideline!E28": Rule(
        "line",
        "workers_compensation",
        (("employees", "less_than", 3),),
        "decline",
        "Fewer than three employees",
    ),
    "Synthetic Guideline!E29": Rule(
        "line",
        "workers_compensation",
        (("governing_state", "is_one_of", "FL, LA"),),
        "decline",
        "Workers compensation governed by Florida or Louisiana",
    ),
    "Synthetic Guideline!E30": Rule(
        "line",
        "workers_compensation",
        (("employees", "greater_than", 100),),
        "refer",
        "More than 100 employees",
        MANAGER,
    ),
    "Synthetic Guideline!E31": NeedsPerson(
        "Compares the line's governing state with the insured's state: two fields."
    ),
    "Synthetic Guideline!E32": NeedsPerson(
        "No field holds leased or agency labour; judged from the application."
    ),
    # 6. Umbrella and excess
    "Synthetic Guideline!E33": Rule(
        "underlying_policy",
        "excess",
        (
            ("line", "equals", "employers_liability"),
            ("limit_each", "less_than", 1000000),
        ),
        "decline",
        "Underlying employers liability limit below $1,000,000",
    ),
    "Synthetic Guideline!E34": Rule(
        "line",
        "excess",
        (
            ("attachment_point", "less_than", 2000000),
            ("limit_requested", "greater_than", 10000000),
        ),
        "refer",
        "A lead layer with a limit above $10,000,000",
        CUO,
    ),
    "Synthetic Guideline!E35": Rule(
        "underlying_policy",
        "excess",
        (
            ("line", "equals", "general_liability"),
            ("limit_aggregate", "less_than", 2000000),
        ),
        "refer",
        "Underlying general liability aggregate below $2,000,000",
        MANAGER,
    ),
    "Synthetic Guideline!E36": NeedsPerson(
        "Compares the line's attachment point with each underlying policy's limit: two "
        "fields, on two records."
    ),
    "Synthetic Guideline!E37": NeedsPerson(
        "Compares an underlying policy's period with the submission's own dates: two fields, "
        "on two records."
    ),
    # 7. Property
    "Synthetic Guideline!E38": Rule(
        "building",
        "property",
        (
            ("construction_type", "equals", "frame"),
            ("stories", "greater_than", 3),
        ),
        "decline",
        "A frame building of more than three storeys",
    ),
    "Synthetic Guideline!E39": Rule(
        "building",
        "property",
        (
            ("protection_class", "equals", 10),
            ("sprinklered", "equals", "no"),
        ),
        "decline",
        "A building without sprinklers in protection class 10",
    ),
    "Synthetic Guideline!E40": Rule(
        "location",
        "property",
        (("grade_storm_surge", "equals", "very_high"),),
        "decline",
        "A premises graded very high for storm surge",
    ),
    "Synthetic Guideline!E41": Rule(
        "building",
        "property",
        (("year_built", "less_than", 1950),),
        "refer",
        "Built before 1950",
        MANAGER,
    ),
    "Synthetic Guideline!E42": Rule(
        "building",
        "property",
        (("total_insured_value", "greater_than", 25000000),),
        "refer",
        "A building with more than $25,000,000 total insured value",
        HEAD,
    ),
    "Synthetic Guideline!E43": Rule(
        "building",
        "property",
        (("protection_class", "greater_than", 8),),
        "refer",
        "A building in protection class 9 or 10",
        MANAGER,
    ),
    "Synthetic Guideline!E44": Rule(
        "location",
        "property",
        (("grade_flood", "is_one_of", "high, very_high"),),
        "refer",
        "A premises graded high or very high for flood",
        MANAGER,
    ),
    "Synthetic Guideline!E45": Rule(
        "location",
        "property",
        (("grade_earthquake", "equals", "very_high"),),
        "refer",
        "A premises graded very high for earthquake",
        CUO,
    ),
    "Synthetic Guideline!E46": NeedsPerson(_SHARE),
    "Synthetic Guideline!E47": NeedsPerson(
        "No field holds vacancy; read from the schedule and the application."
    ),
    # 8. Authority
    "Synthetic Guideline!E48": NeedsPerson(
        "Says where the figures of authority are kept and who may change them; it tests "
        "nothing on a submission."
    ),
    "Synthetic Guideline!E49": AuthorityCheck(
        "general_liability", "max_liability_limit", "limit_requested"
    ),
    "Synthetic Guideline!E50": AuthorityCheck(
        "commercial_auto", "max_liability_limit", "limit_requested"
    ),
    "Synthetic Guideline!E51": AuthorityCheck(
        "workers_compensation", "max_liability_limit", "limit_requested"
    ),
    "Synthetic Guideline!E52": AuthorityCheck("excess", "max_liability_limit", "limit_requested"),
    "Synthetic Guideline!E53": AuthorityCheck(
        "property", "max_total_insured_value", "total_insured_value"
    ),
    "Synthetic Guideline!E54": AfterRating(
        "The account's premium, set against the premium figure in the handler's letter of "
        "authority."
    ),
    "Synthetic Guideline!E55": NeedsPerson(
        "Says who may set a prohibition aside (`DECLINE_SET_ASIDE_BY`); it tests nothing on a "
        "submission."
    ),
    # 9. Pricing and terms
    "Synthetic Guideline!E56": AfterRating(
        "How far the quote departs from the figure the rating system gives."
    ),
    "Synthetic Guideline!E57": AfterRating("The credits given on the quote."),
    "Synthetic Guideline!E58": AfterRating("The renewal's premium beside the expiring policy's."),
    "Synthetic Guideline!E59": AfterRating(
        "The premium for the layer, against the company's minimum."
    ),
}
