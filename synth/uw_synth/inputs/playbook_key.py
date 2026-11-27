"""The answer key to the owner's playbook (`playbook.xlsx`): what each passage is, confirmed
by the owner. Pure data.

The playbook's cells are free text, so unlike the appetite grid what a passage should become
cannot be read mechanically from the cell. Each passage, keyed by its cell ("Synthetic
Playbook!D5", the locator the upload splitter gives it), is one of:

- a rule: what it applies to, the line, up to four conditions (field, comparison, value) and
  an outcome that is only ever `flag` (a red flag), `prefer` (a green flag) or `comment`,
  with the message a person sees;
- a "look for": the one sentence saying what to find in the documents, and the colour of
  the flag it raises: red, unless the passage plainly names a good sign (green);
- a note, kept as written.

`derive.py` joins this key to the cells and writes `playbook-flags.xlsx`. Change a passage in
the workbook and its entry here together; the research behind each passage is in the docs,
not here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Condition = tuple[str, str, str | int]


@dataclass(frozen=True)
class Rule:
    applies_to: str
    line: str
    conditions: tuple[Condition, ...]
    outcome: Literal["flag", "prefer", "comment"]
    message: str


@dataclass(frozen=True)
class LookFor:
    text: str  # the one sentence saying what to find
    colour: Literal["red", "green"] = "red"


@dataclass(frozen=True)
class Note:
    """Kept as the passage is written."""


Entry = Rule | LookFor | Note
NOTE = Note()

KEY: dict[str, Entry] = {
    # Row 5: All industries
    "Synthetic Playbook!D5": Rule(
        "line",
        "general_liability",
        (("claims_5y_count", "greater_than", 2),),
        "flag",
        "Three or more general liability claims in five years",
    ),
    "Synthetic Playbook!E5": LookFor(
        "A driver with an at-fault crash, reckless driving or failure to yield in the last "
        "three years."
    ),
    "Synthetic Playbook!F5": LookFor("Rapid hiring, heavy seasonal staffing or high turnover."),
    "Synthetic Playbook!G5": Rule(
        "line",
        "excess",
        (("attachment_point", "less_than", 1000000),),
        "flag",
        "Excess attaches below $1,000,000",
    ),
    "Synthetic Playbook!H5": Rule(
        "building",
        "property",
        (
            ("construction_type", "equals", "frame"),
            ("sprinklered", "equals", "no"),
        ),
        "flag",
        "A frame building without sprinklers",
    ),
    # Row 6: All industries
    "Synthetic Playbook!D6": Rule(
        "line",
        "general_liability",
        (("years_in_business", "less_than", 3),),
        "flag",
        "In business under three years",
    ),
    "Synthetic Playbook!E6": Rule(
        "vehicle_group",
        "commercial_auto",
        (
            ("truck_size", "is_one_of", "heavy, extra_heavy"),
            ("radius", "equals", "long_distance"),
        ),
        "flag",
        "Heavy trucks on long distance",
    ),
    "Synthetic Playbook!F6": Rule(
        "line",
        "workers_compensation",
        (("claims_5y_count", "greater_than", 4),),
        "flag",
        "Five or more workers compensation claims in five years",
    ),
    "Synthetic Playbook!G6": Rule(
        "underlying_policy",
        "excess",
        (
            ("line", "equals", "commercial_auto"),
            ("limit_each", "less_than", 1000000),
        ),
        "flag",
        "Underlying auto limit below $1,000,000",
    ),
    "Synthetic Playbook!H6": Rule(
        "building",
        "property",
        (("roof_age", "greater_than", 20),),
        "flag",
        "A roof more than 20 years old",
    ),
    # Row 7: All industries
    "Synthetic Playbook!D7": NOTE,
    "Synthetic Playbook!E7": NOTE,
    "Synthetic Playbook!F7": LookFor("Employees who drive as a regular part of the job."),
    "Synthetic Playbook!G7": Rule(
        "line",
        "excess",
        (("limit_requested", "greater_than", 10000000),),
        "comment",
        "Excess limit above $10,000,000: senior review of capacity",
    ),
    "Synthetic Playbook!H7": LookFor("Buildings or floors standing vacant."),
    # Row 8: Alarm contractors (Construction)
    "Synthetic Playbook!D8": LookFor(
        "Fire alarm or life-safety work, or central-station monitoring run or resold."
    ),
    "Synthetic Playbook!E8": Rule(
        "line",
        "commercial_auto",
        (
            ("industry_type", "equals", "alarm_contractors"),
            ("power_units", "greater_than", 25),
        ),
        "comment",
        "More than 25 power units: ask for the driver standards",
    ),
    "Synthetic Playbook!F8": LookFor(
        "Work at height from ladders or lifts, or on active construction sites."
    ),
    "Synthetic Playbook!G8": NOTE,
    "Synthetic Playbook!H8": LookFor(
        "Copper cable and devices kept in the shop or in vans overnight."
    ),
    # Row 9: Construction
    "Synthetic Playbook!D9": LookFor("Condominiums, townhouses or tract housing built for sale."),
    "Synthetic Playbook!E9": LookFor(
        "Out-of-service orders or public safety scores over threshold."
    ),
    "Synthetic Playbook!F9": Rule(
        "line",
        "workers_compensation",
        (
            ("industry_type", "equals", "construction"),
            ("employees", "less_than", 10),
        ),
        "flag",
        "Fewer than 10 employees",
    ),
    "Synthetic Playbook!G9": NOTE,
    "Synthetic Playbook!H9": LookFor("Welding, cutting or torch work in the shop."),
    # Row 10: Construction
    "Synthetic Playbook!D10": LookFor(
        "Subcontractors used without a written agreement or certificates."
    ),
    "Synthetic Playbook!F10": LookFor("Roofing or regular work at height."),
    "Synthetic Playbook!G10": Rule(
        "line",
        "excess",
        (
            ("industry_type", "equals", "construction"),
            ("governing_state", "equals", "NY"),
        ),
        "flag",
        "Construction in New York: strict liability for falls from height",
    ),
    "Synthetic Playbook!H10": Rule(
        "location",
        "property",
        (
            ("industry_type", "equals", "construction"),
            ("grade_theft", "is_one_of", "high, very_high"),
        ),
        "flag",
        "A premises graded high or very high for theft",
    ),
    # Row 11: HVAC (Construction)
    "Synthetic Playbook!D11": LookFor("Fuel-fired work, or a carbon monoxide incident."),
    "Synthetic Playbook!E11": Rule(
        "vehicle",
        "commercial_auto",
        (
            ("industry_type", "equals", "hvac"),
            ("vehicle_age", "greater_than", 12),
        ),
        "comment",
        "A vehicle more than 12 years old",
    ),
    "Synthetic Playbook!F11": LookFor(
        "Torch brazing or welding, or asbestos or lead in retrofit work."
    ),
    "Synthetic Playbook!G11": LookFor(
        "Apartment buildings, schools or care homes among the customers."
    ),
    "Synthetic Playbook!H11": LookFor(
        "Copper coil, tubing or condensing units stored in an open yard."
    ),
    # Row 12: Golf Courses & Golf Facilities - Eagle 3SM (Hospitality)
    "Synthetic Playbook!D12": LookFor(
        "Golf carts on or across public streets, or drivers under 16."
    ),
    "Synthetic Playbook!E12": Rule(
        "vehicle_group",
        "commercial_auto",
        (
            ("industry_type", "equals", "golf_courses_golf_facilities_eagle_3sm"),
            ("vehicle_type", "equals", "public"),
        ),
        "flag",
        "Passenger-carrying vehicles on the schedule",
    ),
    "Synthetic Playbook!F12": LookFor("Mowing on slopes."),
    "Synthetic Playbook!G12": LookFor("Banquets, a bar or outings with alcohol served."),
    "Synthetic Playbook!H12": LookFor("Golf carts charged inside or beneath the clubhouse."),
    # Row 13: Hospitality (Non-Hotel/Restaurant) (Hospitality)
    "Synthetic Playbook!D13": LookFor(
        "Alcohol served past midnight, or an earlier assault, fight or weapon incident."
    ),
    "Synthetic Playbook!E13": LookFor(
        "Valet parking, guest shuttles or staff driving their own cars to events."
    ),
    "Synthetic Playbook!F13": NOTE,
    "Synthetic Playbook!G13": LookFor(
        "An assault and battery exclusion or sublimit on the underlying policy."
    ),
    "Synthetic Playbook!H13": LookFor(
        "Pyrotechnics, open flame, or foam and fabric finishes inside the venue."
    ),
    # Row 14: Hospitality (Non-Hotel/Restaurant) (Hospitality)
    "Synthetic Playbook!D14": Rule(
        "location",
        "general_liability",
        (
            ("industry_type", "equals", "hospitality_non_hotel_restaurant"),
            ("grade_assault", "is_one_of", "high, very_high"),
        ),
        "flag",
        "A premises graded high or very high for assault",
    ),
    "Synthetic Playbook!H14": Rule(
        "building",
        "property",
        (
            ("industry_type", "equals", "hospitality_non_hotel_restaurant"),
            ("sprinklered", "equals", "no"),
        ),
        "flag",
        "A venue without sprinklers",
    ),
    # Row 15: Restaurants (Hospitality)
    "Synthetic Playbook!D15": LookFor(
        "Alcohol above about 40% of receipts, service past midnight, or entertainment and dancing."
    ),
    "Synthetic Playbook!E15": LookFor(
        "Delivery by employees in their own cars, or delivery time promises."
    ),
    "Synthetic Playbook!F15": NOTE,
    "Synthetic Playbook!G15": Rule(
        "underlying_policy",
        "excess",
        (
            ("industry_type", "equals", "restaurants"),
            ("line", "equals", "general_liability"),
            ("limit_each", "less_than", 1000000),
        ),
        "flag",
        "Underlying general liability limit below $1,000,000",
    ),
    "Synthetic Playbook!H15": LookFor(
        "Deep fryers, or the date the hood and duct were last cleaned."
    ),
    # Row 16: Insurance - Agents, Companies, etc. (Professional Services)
    "Synthetic Playbook!D16": NOTE,
    "Synthetic Playbook!E16": LookFor("Field staff driving daily in their own cars."),
    "Synthetic Playbook!F16": Rule(
        "line",
        "workers_compensation",
        (
            ("industry_type", "equals", "insurance_agents_companies_etc"),
            ("claims_5y_count", "greater_than", 2),
        ),
        "comment",
        "Three or more workers compensation claims in five years, unusual for an office",
    ),
    "Synthetic Playbook!G16": NOTE,
    "Synthetic Playbook!H16": NOTE,
    # Row 17: Security Brokers (Professional Services)
    "Synthetic Playbook!D17": LookFor("Client events where the firm serves alcohol."),
    "Synthetic Playbook!E17": LookFor(
        "Travelling wholesalers or advisers, car allowances or frequent rentals."
    ),
    "Synthetic Playbook!F17": LookFor(
        "Representatives engaged as independent contractors without their own cover."
    ),
    "Synthetic Playbook!G17": NOTE,
    "Synthetic Playbook!H17": Rule(
        "building",
        "property",
        (
            ("industry_type", "equals", "security_brokers"),
            ("year_built", "less_than", 1980),
        ),
        "comment",
        "Built before 1980: ask whether the wiring has been renewed",
    ),
    # Row 18: Trusts (Professional Services)
    "Synthetic Playbook!D18": LookFor(
        "Real property, farms, timberland or an operating business held in trust."
    ),
    "Synthetic Playbook!E18": LookFor("Vehicles or farm equipment titled to a trust."),
    "Synthetic Playbook!F18": LookFor(
        "Farm, building or maintenance workers employed by the trust."
    ),
    "Synthetic Playbook!G18": Rule(
        "line",
        "excess",
        (
            ("industry_type", "equals", "trusts"),
            ("named_insured_count", "greater_than", 5),
        ),
        "flag",
        "More than five named insureds",
    ),
    "Synthetic Playbook!H18": LookFor("Trust-held buildings standing vacant."),
    # Row 19: Commercial Property Owners (Non-Residential) (Real Estate)
    "Synthetic Playbook!D19": LookFor(
        "Parking lots and walkways the owner keeps, or a contractor without a written agreement."
    ),
    "Synthetic Playbook!E19": NOTE,
    "Synthetic Playbook!F19": LookFor(
        "Janitorial or maintenance work done by the owner's own employees."
    ),
    "Synthetic Playbook!G19": LookFor("Tenants open late at night."),
    "Synthetic Playbook!H19": LookFor("A restaurant or other cooking tenant."),
    # Row 20: Commercial Property Owners (Non-Residential) (Real Estate)
    "Synthetic Playbook!D20": Rule(
        "location",
        "general_liability",
        (
            ("industry_type", "equals", "commercial_property_owners_non_residential"),
            ("grade_robbery", "is_one_of", "high, very_high"),
        ),
        "flag",
        "A premises graded high or very high for robbery",
    ),
    "Synthetic Playbook!H20": Rule(
        "location",
        "property",
        (
            ("industry_type", "equals", "commercial_property_owners_non_residential"),
            ("grade_hail", "is_one_of", "high, very_high"),
        ),
        "comment",
        "A premises graded high or very high for hail: ask the roof year",
    ),
    # Row 21: Habitational (Real Estate)
    "Synthetic Playbook!D21": LookFor(
        "An earlier violent incident on the premises, or security equipment reported broken."
    ),
    "Synthetic Playbook!E21": Rule(
        "vehicle_group",
        "commercial_auto",
        (
            ("industry_type", "equals", "habitational"),
            ("vehicle_type", "equals", "public"),
        ),
        "flag",
        "Passenger-carrying vehicles on the schedule",
    ),
    "Synthetic Playbook!F21": LookFor("Staff who work alone on site or live there."),
    "Synthetic Playbook!G21": LookFor("Student or subsidised housing."),
    "Synthetic Playbook!H21": Rule(
        "building",
        "property",
        (
            ("industry_type", "equals", "habitational"),
            ("sprinklered", "equals", "no"),
        ),
        "flag",
        "An apartment building without sprinklers",
    ),
    # Row 22: Habitational (Real Estate)
    "Synthetic Playbook!D22": Rule(
        "location",
        "general_liability",
        (
            ("industry_type", "equals", "habitational"),
            ("grade_assault", "is_one_of", "high, very_high"),
        ),
        "flag",
        "A premises graded high or very high for assault",
    ),
    "Synthetic Playbook!G22": Rule(
        "line",
        "excess",
        (
            ("industry_type", "equals", "habitational"),
            ("attachment_point", "less_than", 2000000),
        ),
        "flag",
        "Habitational excess attaches below $2,000,000",
    ),
    "Synthetic Playbook!H22": Rule(
        "building",
        "property",
        (
            ("industry_type", "equals", "habitational"),
            ("year_built", "less_than", 1975),
        ),
        "flag",
        "Built before 1975",
    ),
    # Row 23: Habitational (Real Estate)
    "Synthetic Playbook!D23": LookFor(
        "A swimming pool, or wooden balconies, decks or outside stairs."
    ),
    "Synthetic Playbook!H23": LookFor(
        "Polybutylene or galvanised pipe, aluminium wiring, or water heaters over ten years old."
    ),
    # Row 24: Real Estate Owners and Managers (Real Estate)
    "Synthetic Playbook!D24": LookFor(
        "Apartments or public-facing properties inside a schedule described as commercial."
    ),
    "Synthetic Playbook!E24": LookFor("Employees driving their own cars between sites."),
    "Synthetic Playbook!F24": NOTE,
    "Synthetic Playbook!G24": Rule(
        "line",
        "excess",
        (
            ("industry_type", "equals", "real_estate_owners_and_managers"),
            ("named_insured_count", "greater_than", 10),
        ),
        "comment",
        "More than ten named insureds: check each against the underlying policies",
    ),
    "Synthetic Playbook!H24": NOTE,
    # Row 25: Auto and Truck Dealers (Retail)
    "Synthetic Playbook!D25": LookFor(
        "Unaccompanied test drives, or loaners without a licence and insurance check."
    ),
    "Synthetic Playbook!E25": LookFor(
        "Dealer plates or demonstrators used by family or for personal use."
    ),
    "Synthetic Playbook!F25": NOTE,
    "Synthetic Playbook!G25": LookFor(
        "High-performance stock, or a transporter truck run by the dealer."
    ),
    "Synthetic Playbook!H25": LookFor(
        "Spray painting on site, or flammable liquids and waste in the service bays."
    ),
    # Row 26: Auto and Truck Dealers (Retail)
    "Synthetic Playbook!E26": Rule(
        "line",
        "commercial_auto",
        (
            ("industry_type", "equals", "auto_and_truck_dealers"),
            ("claims_5y_count", "greater_than", 5),
        ),
        "flag",
        "Six or more auto claims in five years",
    ),
    "Synthetic Playbook!H26": Rule(
        "location",
        "property",
        (
            ("industry_type", "equals", "auto_and_truck_dealers"),
            ("grade_hail", "is_one_of", "high, very_high"),
        ),
        "flag",
        "Open-lot stock at a premises graded high or very high for hail",
    ),
    # Row 27: Equipment and Party Rental (Retail)
    "Synthetic Playbook!D27": LookFor("Inflatables rented out."),
    "Synthetic Playbook!E27": Rule(
        "vehicle_group",
        "commercial_auto",
        (
            ("industry_type", "equals", "equipment_and_party_rental"),
            ("truck_size", "is_one_of", "heavy, extra_heavy"),
        ),
        "comment",
        "Heavy trucks hauling equipment: ask how loads are secured",
    ),
    "Synthetic Playbook!F27": LookFor("Seasonal set-up crews, or tents raised near power lines."),
    "Synthetic Playbook!G27": LookFor("Aerial lifts or towable trailers rented to the public."),
    "Synthetic Playbook!H27": LookFor(
        "Battery equipment charged indoors beside stock, or fuel or propane cylinders stored "
        "inside."
    ),
    # Row 28: Equipment and Party Rental (Retail)
    "Synthetic Playbook!D28": LookFor("Large tents put up at public events."),
    "Synthetic Playbook!H28": Rule(
        "location",
        "property",
        (
            ("industry_type", "equals", "equipment_and_party_rental"),
            ("grade_theft", "is_one_of", "high, very_high"),
        ),
        "flag",
        "A premises graded high or very high for theft",
    ),
    # Row 29: Equipment Dealers (Retail)
    "Synthetic Playbook!D29": LookFor(
        "A rental fleet beside sales, or used or modified machines sold."
    ),
    "Synthetic Playbook!E29": Rule(
        "vehicle_group",
        "commercial_auto",
        (
            ("industry_type", "equals", "equipment_dealers"),
            ("truck_size", "equals", "extra_heavy"),
        ),
        "flag",
        "Extra-heavy trucks moving machines",
    ),
    "Synthetic Playbook!F29": LookFor(
        "Field technicians working alone, or work under raised buckets, booms or lift arms."
    ),
    "Synthetic Playbook!G29": NOTE,
    "Synthetic Playbook!H29": LookFor("A repair shop with welding, or oily rags kept in the open."),
    # Row 30: Equipment Dealers (Retail)
    "Synthetic Playbook!E30": LookFor("Hauliers hired with no written agreement."),
    "Synthetic Playbook!H30": Rule(
        "location",
        "property",
        (
            ("industry_type", "equals", "equipment_dealers"),
            ("grade_theft", "is_one_of", "high, very_high"),
        ),
        "flag",
        "A premises graded high or very high for theft",
    ),
}
