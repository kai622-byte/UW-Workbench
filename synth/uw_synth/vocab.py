"""Word lists and industry profiles the generator draws from. All invented."""

from __future__ import annotations

from dataclasses import dataclass

FIRST_NAMES = [
    "Adaeze", "Alma", "Anders", "Beatriz", "Callum", "Darius", "Elena", "Farah", "Gideon",
    "Hana", "Imani", "Jorge", "Keiko", "Lachlan", "Mireille", "Nikhil", "Odette", "Pavel",
    "Quentin", "Rosalind", "Santiago", "Tamsin", "Ulises", "Verity", "Wendell", "Xiomara",
    "Yusuf", "Zelda",
]  # fmt: skip
LAST_NAMES = [
    "Abernathy", "Balogun", "Castellanos", "Drummond", "Eklund", "Fairweather", "Galloway",
    "Hartigan", "Ibarra", "Jaramillo", "Kowalczyk", "Lindqvist", "Mbeki", "Nakagawa",
    "Okonkwo", "Pemberton", "Quillen", "Rasmussen", "Szymanski", "Thackeray", "Underhill",
    "Varga", "Whitlock", "Yamamoto", "Zielinski",
]  # fmt: skip

NAME_STEMS = [
    "Brindlewood", "Copperleaf", "Dunmarrow", "Elkwater", "Fennimoor", "Gallowick",
    "Harrowgate", "Ironvale", "Juniper Fork", "Kestrel Point", "Larchmere", "Mossbank",
    "Netherby", "Oxbow Reach", "Pinecastle", "Quarrystone", "Redfern Hollow", "Saltmarsh",
    "Tamarack", "Umberfield", "Vesperhill", "Wrenfield", "Yarrowdale", "Zephyr Ridge",
    "Ashgrove", "Bellhaven", "Cinderford", "Driftwood Bay", "Emberton", "Foxglove",
]  # fmt: skip
ENTITY_SUFFIXES = ["LLC", "Inc.", "Co.", "Corp.", "Ltd.", "Group LLC"]

BROKER_STEMS = [
    "Aldergate", "Birchline", "Cobaltshore", "Dovetail", "Eastmark", "Fathom & Lyle",
    "Greywether", "Hollowell", "Inchmarlo", "Jessamine", "Kingsmere", "Lodestar Row",
]  # fmt: skip
BROKER_SUFFIXES = [
    "Insurance Brokers",
    "Risk Partners",
    "Insurance Agency",
    "Commercial Insurance Services",
]

PRIOR_CARRIERS = [
    "Larkmoor Casualty",
    "Thistledown Mutual",
    "Greyfriars Indemnity",
    "Windlass Specialty",
    "Orchard & Vane Insurance",
    "Stonechat Assurance",
]

STREET_NAMES = [
    "Alder", "Cannery", "Depot", "Foundry", "Granary", "Harbor", "Industrial", "Juniper",
    "Kiln", "Mill", "Orchard", "Quarry", "Railroad", "Sawmill", "Tannery", "Wharf",
    "Commerce", "Market", "Meridian", "Prospect",
]  # fmt: skip
STREET_TYPES = ["St", "Ave", "Rd", "Blvd", "Way", "Pkwy", "Dr"]

# Real US cities (public geography) so later hazard lookups have something to find.
# (city, state, county, postal code, latitude, longitude, typical protection class)
CITIES: list[tuple[str, str, str, str, float, float, int]] = [
    ("Tulsa", "OK", "Tulsa", "74103", 36.154, -95.993, 3),
    ("Spokane", "WA", "Spokane", "99201", 47.659, -117.426, 3),
    ("Chattanooga", "TN", "Hamilton", "37402", 35.046, -85.309, 3),
    ("Des Moines", "IA", "Polk", "50309", 41.587, -93.625, 3),
    ("Fresno", "CA", "Fresno", "93721", 36.737, -119.787, 3),
    ("Baton Rouge", "LA", "East Baton Rouge", "70801", 30.451, -91.187, 2),
    ("Wilmington", "NC", "New Hanover", "28401", 34.226, -77.945, 3),
    ("Boise", "ID", "Ada", "83702", 43.615, -116.202, 3),
    ("Albuquerque", "NM", "Bernalillo", "87102", 35.084, -106.650, 2),
    ("Grand Rapids", "MI", "Kent", "49503", 42.963, -85.668, 3),
    ("Savannah", "GA", "Chatham", "31401", 32.081, -81.091, 3),
    ("Rochester", "NY", "Monroe", "14604", 43.157, -77.609, 2),
    ("Corpus Christi", "TX", "Nueces", "78401", 27.800, -97.396, 2),
    ("Lexington", "KY", "Fayette", "40507", 38.041, -84.504, 3),
    ("Reno", "NV", "Washoe", "89501", 39.530, -119.814, 3),
    ("Duluth", "MN", "St. Louis", "55802", 46.787, -92.100, 4),
    ("Mobile", "AL", "Mobile", "36602", 30.694, -88.043, 3),
    ("Bend", "OR", "Deschutes", "97701", 44.058, -121.315, 4),
    ("Harrisburg", "PA", "Dauphin", "17101", 40.264, -76.884, 4),
    ("Fort Collins", "CO", "Larimer", "80524", 40.585, -105.084, 3),
    ("Pensacola", "FL", "Escambia", "32502", 30.421, -87.217, 3),
    ("Springfield", "MO", "Greene", "65806", 37.209, -93.292, 3),
    ("Billings", "MT", "Yellowstone", "59101", 45.783, -108.501, 4),
    ("Toledo", "OH", "Lucas", "43604", 41.653, -83.538, 3),
]  # fmt: skip


@dataclass(frozen=True)
class GLClass:
    code: str
    description: str
    basis: str  # payroll | sales | area


@dataclass(frozen=True)
class IndustryProfile:
    key: str
    naics: str
    naics_description: str
    name_words: tuple[str, ...]  # appended to a stem to make a business name
    occupancies: tuple[str, ...]
    constructions: tuple[str, ...]  # likely construction types, most likely first
    sqft: tuple[int, int]
    building_cost_per_sqft: tuple[int, int]
    contents_ratio: tuple[float, float]  # contents value as a share of building value
    revenue_per_sqft: tuple[int, int]
    payroll_ratio: tuple[float, float]  # payroll as a share of revenue
    max_locations: int
    sprinkler_chance: float
    gl_classes: tuple[GLClass, ...]
    property_claims: tuple[str, ...]
    liability_claims: tuple[str, ...]
    claim_frequency: float  # expected claims per year, all lines


FR = "fire_resistive"
MFR = "modified_fire_resistive"
MNC = "masonry_non_combustible"
NC = "non_combustible"
JM = "joisted_masonry"
FRAME = "frame"

PROFILES: tuple[IndustryProfile, ...] = (
    IndustryProfile(
        "restaurant",
        "722511",
        "Full-service restaurants",
        ("Kitchen", "Grill", "Tavern", "Bistro", "Chophouse"),
        ("Restaurant with commercial cooking",),
        (JM, FRAME, MNC),
        (2_500, 9_000),
        (160, 260),
        (0.25, 0.5),
        (250, 600),
        (0.28, 0.36),
        3,
        0.45,
        (
            GLClass(
                "GL-2110", "Restaurants, table service, with alcohol under 30% of sales", "sales"
            ),
        ),
        (
            "Kitchen hood fire",
            "Walk-in cooler failure, spoiled stock",
            "Burst pipe in dining room",
            "Wind damage to patio awning",
        ),
        (
            "Customer slipped on wet floor near entrance",
            "Alleged foodborne illness",
            "Customer burned by hot plate",
            "Trip over uneven patio paving",
        ),
        1.1,
    ),
    IndustryProfile(
        "grocery",
        "445110",
        "Supermarkets and other grocery retailers",
        ("Market", "Grocers", "Food Mart", "Provisions"),
        ("Grocery store",),
        (MNC, NC, JM),
        (12_000, 45_000),
        (130, 200),
        (0.35, 0.6),
        (300, 550),
        (0.10, 0.14),
        4,
        0.7,
        (GLClass("GL-1310", "Grocery stores, no fuel sales", "sales"),),
        (
            "Refrigeration compressor failure, spoiled stock",
            "Roof leak over produce section",
            "Vehicle struck storefront",
            "Hail damage to rooftop units",
        ),
        (
            "Customer slipped on spilled liquid in aisle",
            "Shopping cart struck parked vehicle",
            "Customer struck by falling stock",
            "Alleged foreign object in prepared food",
        ),
        1.4,
    ),
    IndustryProfile(
        "machine_shop",
        "332710",
        "Machine shops",
        ("Machine Works", "Precision Machining", "Tool & Die", "Metalcraft"),
        ("Metalworking shop",),
        (NC, MNC, JM),
        (8_000, 40_000),
        (110, 180),
        (0.6, 1.2),
        (150, 320),
        (0.26, 0.38),
        2,
        0.5,
        (
            GLClass("GL-3420", "Machine shops, job work", "payroll"),
            GLClass("GL-3421", "Metal goods manufacturing, products", "sales"),
        ),
        (
            "Electrical fire in control cabinet",
            "Lightning damage to CNC equipment",
            "Theft of copper stock",
            "Sprinkler line freeze and discharge",
        ),
        (
            "Delivery driver injured on loading dock",
            "Alleged defective machined part",
            "Visitor struck by forklift",
        ),
        0.6,
    ),
    IndustryProfile(
        "warehouse",
        "493110",
        "General warehousing and storage",
        ("Logistics", "Warehousing", "Distribution", "Storage & Transfer"),
        ("Warehouse, general merchandise",),
        (NC, MNC, MFR),
        (30_000, 180_000),
        (70, 130),
        (0.3, 0.9),
        (40, 110),
        (0.22, 0.32),
        4,
        0.8,
        (GLClass("GL-5210", "Warehouses, general merchandise, for others", "area"),),
        (
            "Roof collapse under snow load",
            "Forklift struck racking, stock collapse",
            "Water damage from roof drain backup",
            "Wind damage to overhead doors",
        ),
        (
            "Truck driver fell from dock plate",
            "Damage to customer goods in storage",
            "Visitor tripped over pallet",
        ),
        0.7,
    ),
    IndustryProfile(
        "office",
        "541211",
        "Offices of certified public accountants",
        ("Advisors", "Accounting Group", "Associates", "Partners"),
        ("Professional office",),
        (FR, MFR, MNC),
        (3_000, 25_000),
        (190, 320),
        (0.1, 0.25),
        (180, 400),
        (0.45, 0.6),
        2,
        0.75,
        (GLClass("GL-6110", "Offices, professional and clerical", "area"),),
        ("Water damage from tenant above", "Theft of laptops", "Power surge damage to servers"),
        ("Visitor slipped on icy walkway", "Client tripped on loose carpet"),
        0.25,
    ),
    IndustryProfile(
        "hardware_store",
        "444140",
        "Hardware retailers",
        ("Hardware", "Supply", "Home & Farm", "Building Supply"),
        ("Retail store, hardware",),
        (JM, MNC, FRAME),
        (6_000, 30_000),
        (110, 180),
        (0.5, 0.9),
        (180, 380),
        (0.13, 0.19),
        3,
        0.4,
        (GLClass("GL-1420", "Hardware and tool stores", "sales"),),
        (
            "Hail damage to roof",
            "Break-in, theft of power tools",
            "Fire in paint storage area",
            "Frozen pipe burst in stockroom",
        ),
        (
            "Customer struck by falling merchandise",
            "Customer slipped in garden centre",
            "Alleged defective ladder sold",
        ),
        0.7,
    ),
    IndustryProfile(
        "hotel",
        "721110",
        "Hotels and motels",
        ("Inn", "Lodge", "Suites", "Motor Hotel"),
        ("Hotel, limited service",),
        (MFR, FR, FRAME, JM),
        (25_000, 90_000),
        (150, 260),
        (0.12, 0.25),
        (60, 140),
        (0.24, 0.33),
        3,
        0.85,
        (
            GLClass("GL-4510", "Hotels and motels, fewer than four storeys, no pool", "sales"),
            GLClass("GL-4511", "Hotels and motels, with pool", "sales"),
        ),
        (
            "Guest room fire",
            "Water damage from failed supply line",
            "Wind damage to roof membrane",
            "Vandalism to lobby",
        ),
        (
            "Guest slipped in bathtub",
            "Guest fell on stairs",
            "Alleged bed bug exposure",
            "Guest property stolen from room",
        ),
        1.3,
    ),
    IndustryProfile(
        "apartments",
        "531110",
        "Lessors of residential buildings and dwellings",
        ("Properties", "Residential Holdings", "Apartments", "Realty Partners"),
        ("Apartment building",),
        (FRAME, JM, MNC),
        (18_000, 120_000),
        (140, 230),
        (0.01, 0.04),
        (14, 26),
        (0.06, 0.12),
        5,
        0.55,
        (GLClass("GL-6410", "Apartment buildings, lessor's risk", "area"),),
        (
            "Unit kitchen fire",
            "Burst pipe, multiple units affected",
            "Hail damage to roofs",
            "Tree fell on carport",
        ),
        (
            "Tenant fell on icy stairs",
            "Visitor bitten by tenant's dog",
            "Child injured on playground",
            "Tenant alleges mould exposure",
        ),
        1.2,
    ),
    IndustryProfile(
        "auto_repair",
        "811111",
        "General automotive repair",
        ("Auto Care", "Garage", "Automotive", "Motor Works"),
        ("Automobile repair shop",),
        (NC, JM, MNC),
        (4_000, 14_000),
        (110, 170),
        (0.3, 0.6),
        (140, 300),
        (0.30, 0.40),
        3,
        0.2,
        (GLClass("GL-7310", "Automobile repair shops, no body work", "payroll"),),
        (
            "Fire from welding sparks",
            "Theft of diagnostic equipment",
            "Vehicle struck bay door",
            "Compressor failure",
        ),
        (
            "Customer slipped on oil in service bay",
            "Alleged faulty brake repair",
            "Customer vehicle damaged on lift",
        ),
        0.8,
    ),
    IndustryProfile(
        "bakery",
        "311812",
        "Commercial bakeries",
        ("Baking", "Bakehouse", "Bread Works", "Bakery"),
        ("Food manufacturing, bakery",),
        (MNC, NC, JM),
        (10_000, 60_000),
        (130, 210),
        (0.5, 1.0),
        (160, 330),
        (0.20, 0.30),
        2,
        0.7,
        (GLClass("GL-3110", "Bakery goods manufacturing", "sales"),),
        (
            "Oven fire",
            "Flour dust ignition in ductwork",
            "Refrigeration breakdown",
            "Water damage from sprinkler discharge",
        ),
        (
            "Alleged undeclared allergen in product",
            "Alleged foreign object in bread",
            "Vendor fell in loading area",
        ),
        0.7,
    ),
    IndustryProfile(
        "woodworking",
        "337110",
        "Wood kitchen cabinet and countertop manufacturing",
        ("Cabinetry", "Millwork", "Woodcraft", "Joinery"),
        ("Woodworking shop",),
        (FRAME, JM, NC),
        (8_000, 35_000),
        (95, 160),
        (0.5, 1.0),
        (120, 260),
        (0.27, 0.37),
        2,
        0.5,
        (
            GLClass("GL-3610", "Cabinet and millwork manufacturing", "payroll"),
            GLClass("GL-3611", "Cabinet installation at customer premises", "payroll"),
        ),
        (
            "Dust collector fire",
            "Finishing booth fire",
            "Theft of hardwood stock",
            "Roof leak damaged finished goods",
        ),
        (
            "Cabinet fell from wall at customer home",
            "Damage to customer flooring during install",
            "Visitor injured in showroom",
        ),
        0.8,
    ),
    IndustryProfile(
        "self_storage",
        "531130",
        "Lessors of miniwarehouses and self-storage units",
        ("Self Storage", "Storage Centers", "Mini Storage", "Lock & Store"),
        ("Self-storage facility",),
        (NC, MNC),
        (30_000, 110_000),
        (55, 100),
        (0.01, 0.03),
        (10, 20),
        (0.08, 0.14),
        5,
        0.3,
        (GLClass("GL-5310", "Self-storage facilities", "area"),),
        (
            "Hail damage to metal roofs",
            "Vehicle struck unit doors",
            "Break-in to multiple units",
            "Wind damage to perimeter fence",
        ),
        ("Customer injured by roll-up door", "Customer slipped on ice in drive aisle"),
        0.5,
    ),
    IndustryProfile(
        "brewery",
        "312120",
        "Breweries",
        ("Brewing", "Brewworks", "Ales", "Fermentory"),
        ("Brewery with taproom",),
        (JM, MNC, NC),
        (6_000, 28_000),
        (140, 230),
        (0.5, 0.9),
        (150, 380),
        (0.22, 0.32),
        2,
        0.55,
        (
            GLClass("GL-3150", "Breweries", "sales"),
            GLClass("GL-2120", "Taprooms, on-premises consumption", "sales"),
        ),
        (
            "Glycol chiller failure, lost batch",
            "Boiler malfunction",
            "Roof leak over taproom",
            "Keg theft",
        ),
        (
            "Patron fell from taproom stool",
            "Alleged contaminated product",
            "Patron slipped on spilled beer",
        ),
        0.8,
    ),
    IndustryProfile(
        "print_shop",
        "323111",
        "Commercial printing (except screen and books)",
        ("Printing", "Press", "Print & Graphics", "Litho"),
        ("Printing plant",),
        (MNC, NC, JM),
        (7_000, 30_000),
        (110, 170),
        (0.7, 1.3),
        (130, 280),
        (0.28, 0.38),
        2,
        0.6,
        (GLClass("GL-3810", "Printing, commercial", "payroll"),),
        (
            "Solvent rag fire",
            "Press damaged by power surge",
            "Paper stock water damage",
            "Forklift struck sprinkler head",
        ),
        ("Courier fell at dock", "Alleged copyright dispute over printed material"),
        0.5,
    ),
)


# -- the owner's appetite guide: 15 sub-industries and their fictional SIC codes ----------
# Copied from the owner's workbook (synth/uw_synth/inputs/appetite-guide.xlsx, sheet
# "Synthetic SIC Mapping"); a test checks they agree. Each sub-industry borrows the
# physical make-up of a profile above (premises, values, claims) and has its own name,
# NAICS code and liability class. NAICS descriptions are public classifications; the
# class codes are our own (`GL-nnnn`), not bureau codes.

AUTO_CLAIMS = (
    "Rear-ended a vehicle at a traffic light",
    "Backed into a parked car in a customer's lot",
    "Side-swiped on the highway while changing lanes",
    "Delivery van struck a fence post",
    "Windshield cracked by road debris",
)
WORKERS_COMPENSATION_CLAIMS = (
    "Employee strained back lifting stock",
    "Employee cut hand on equipment",
    "Slip on wet floor in the back room",
    "Repetitive strain injury to wrist",
    "Fall from a ladder while working overhead",
)


@dataclass(frozen=True)
class SubIndustry:
    # Kept equal to `industry_key(name)`: a test checks it.
    key: str
    name: str
    segment: str
    sic_codes: tuple[str, ...]
    profile: IndustryProfile
    # The kinds of vehicle a commercial auto submission in this class tends to schedule.
    vehicles: tuple[str, ...]


def _like(base_key: str, key: str, naics: str, naics_description: str,
          name_words: tuple[str, ...], gl: GLClass) -> IndustryProfile:  # fmt: skip
    from dataclasses import replace

    base = next(p for p in PROFILES if p.key == base_key)
    return replace(
        base,
        key=key,
        naics=naics,
        naics_description=naics_description,
        name_words=name_words,
        gl_classes=(gl,),
    )


_TRUCKS = ("trucks_tractors_trailers", "private_passenger")
_CARS = ("private_passenger",)

SUB_INDUSTRIES: tuple[SubIndustry, ...] = (
    SubIndustry("alarm_contractors", "Alarm contractors", "Construction", ("2183", "3209"),
                _like("hardware_store", "alarm_contractors", "238210",
                      "Security and fire alarm system installation",
                      ("Alarm", "Security Systems", "Signal Co"),
                      GLClass("GL-5110", "Alarm and security system installation", "payroll")),
                _TRUCKS),
    SubIndustry("construction", "Construction", "Construction", ("5320", "7025", "5900"),
                _like("warehouse", "construction", "236220",
                      "Commercial and institutional building construction",
                      ("Builders", "Construction", "Contracting"),
                      GLClass("GL-5010", "General contractors, commercial building", "payroll")),
                ("trucks_tractors_trailers", "special", "private_passenger")),
    SubIndustry("hvac", "HVAC", "Construction", ("5715", "4767", "7834"),
                _like("machine_shop", "hvac", "238220",
                      "Plumbing, heating and air-conditioning contractors",
                      ("Heating & Air", "Mechanical", "Climate Services"),
                      GLClass("GL-5210", "Heating and air conditioning installation", "payroll")),
                _TRUCKS),
    SubIndustry("golf_courses_golf_facilities_eagle_3sm",
                "Golf Courses & Golf Facilities \u2013 Eagle 3SM", "Hospitality",
                ("9463", "4753", "6811"),
                _like("hotel", "golf_courses", "713910", "Golf courses and country clubs",
                      ("Golf Club", "Links", "Country Club"),
                      GLClass("GL-6110", "Golf courses and clubhouses", "sales")),
                ("special", "private_passenger")),
    SubIndustry("hospitality_non_hotel_restaurant", "Hospitality (Non-Hotel/Restaurant)",
                "Hospitality",
                ("2785", "4056", "3330"),
                _like("brewery", "hospitality_other", "722410", "Drinking places and event venues",
                      ("Event Hall", "Taproom", "Lounge"),
                      GLClass("GL-6210", "Event venues and drinking places", "sales")),
                ("public", "private_passenger")),
    SubIndustry("restaurants", "Restaurants", "Hospitality", ("7642", "8819"),
                next(p for p in PROFILES if p.key == "restaurant"), _CARS),
    SubIndustry("insurance_agents_companies_etc", "Insurance - Agents, Companies, etc.",
                "Professional Services", ("9328", "9550"),
                _like("office", "insurance_agents", "524210", "Insurance agencies and brokerages",
                      ("Insurance Agency", "Assurance Partners", "Risk Advisors"),
                      GLClass("GL-7110", "Insurance agents' offices", "area")),
                _CARS),
    SubIndustry("security_brokers", "Security Brokers", "Professional Services",
                ("5351", "7787", "1044"),
                _like("office", "security_brokers", "523150",
                      "Investment banking and securities intermediation",
                      ("Securities", "Capital Partners", "Investments"),
                      GLClass("GL-7120", "Securities brokers' offices", "area")),
                _CARS),
    SubIndustry("trusts", "Trusts", "Professional Services", ("3776", "9975", "3194"),
                _like("office", "trusts", "525920", "Trusts, estates and agency accounts",
                      ("Trust Company", "Fiduciary Services", "Trust Partners"),
                      GLClass("GL-7130", "Trust companies' offices", "area")),
                _CARS),
    SubIndustry("commercial_property_owners_non_residential",
                "Commercial Property Owners (Non-Residential)",
                "Real Estate", ("5421", "3049", "5581"),
                _like("warehouse", "commercial_property_owners", "531120",
                      "Lessors of nonresidential buildings",
                      ("Properties", "Commercial Realty", "Holdings"),
                      GLClass("GL-8110", "Lessors of commercial buildings", "area")),
                _CARS),
    SubIndustry("habitational", "Habitational", "Real Estate", ("6517", "3976"),
                next(p for p in PROFILES if p.key == "apartments"), _CARS),
    SubIndustry("real_estate_owners_and_managers", "Real Estate Owners and Managers", "Real Estate",
                ("3901", "8490", "8961"),
                _like("self_storage", "real_estate_managers", "531311",
                      "Residential property managers",
                      ("Property Management", "Realty Group", "Estates"),
                      GLClass("GL-8210", "Property managers", "payroll")),
                _CARS),
    SubIndustry("auto_and_truck_dealers", "Auto and Truck Dealers", "Retail",
                ("2467", "0546", "5921"),
                _like("auto_repair", "auto_truck_dealers", "441110", "New car dealers",
                      ("Motors", "Auto Sales", "Truck Center"),
                      GLClass("GL-9110", "Automobile and truck dealers", "sales")),
                ("dealers_garages", "private_passenger")),
    SubIndustry("equipment_and_party_rental", "Equipment and Party Rental", "Retail",
                ("6017", "4472"),
                _like("warehouse", "equipment_party_rental", "532310", "General rental centers",
                      ("Rentals", "Party Rental", "Equipment Rental"),
                      GLClass("GL-9210", "Equipment and party rental", "sales")),
                _TRUCKS),
    SubIndustry("equipment_dealers", "Equipment Dealers", "Retail", ("5442", "0723", "3212"),
                _like("hardware_store", "equipment_dealers", "423810",
                      "Construction and mining machinery wholesalers",
                      ("Equipment", "Machinery", "Implement Co"),
                      GLClass("GL-9310", "Machinery and equipment dealers", "sales")),
                ("trucks_tractors_trailers", "special")),
)  # fmt: skip

# A code the owner's mapping does not hold, for a submission that needs information.
UNMAPPED_SIC = "9999"


# -- generator 0.6.0: our own class tables, named insureds, offices, sanctions -----------
# Exposure research section 5: the synthetic world has its own classes. Workers
# compensation classes are measured by payroll; each has a group and a hazard group of our
# own invention (five grades, "Low" to "Severe"). Codes and words are ours, never a bureau's.


@dataclass(frozen=True)
class WCClass:
    code: str
    description: str
    group: str
    hazard_group: str
    wage: tuple[int, int]  # a plausible annual wage band, for the employee count


WC_CLASSES: tuple[WCClass, ...] = (
    WCClass("WC-0110", "Office and clerical staff", "Office", "Low", (42_000, 68_000)),
    WCClass("WC-0120", "Outside sales and account staff", "Office", "Low", (55_000, 90_000)),
    WCClass("WC-0210", "Alarm and security system installers", "Field trades", "Moderate",
            (46_000, 70_000)),
    WCClass("WC-0220", "Building construction field crews", "Field trades", "Severe",
            (50_000, 78_000)),
    WCClass("WC-0230", "Heating and cooling technicians", "Field trades", "Elevated",
            (48_000, 74_000)),
    WCClass("WC-0310", "Golf course grounds and maintenance crews", "Grounds and property",
            "Moderate", (32_000, 48_000)),
    WCClass("WC-0320", "Event venue, bar and taproom staff", "Hospitality", "Moderate",
            (26_000, 40_000)),
    WCClass("WC-0330", "Restaurant kitchen and dining staff", "Hospitality", "Moderate",
            (26_000, 40_000)),
    WCClass("WC-0410", "Building maintenance and repair staff", "Grounds and property",
            "Elevated", (38_000, 58_000)),
    WCClass("WC-0420", "Residential building leasing and cleaning staff", "Grounds and property",
            "Moderate", (32_000, 50_000)),
    WCClass("WC-0510", "Vehicle sales and showroom staff", "Retail and sales", "Low",
            (45_000, 80_000)),
    WCClass("WC-0520", "Vehicle service technicians", "Retail and sales", "Elevated",
            (42_000, 66_000)),
    WCClass("WC-0610", "Rental yard, set-up and delivery crews", "Transport and yard", "High",
            (34_000, 52_000)),
    WCClass("WC-0620", "Equipment yard and repair shop staff", "Transport and yard", "High",
            (40_000, 62_000)),
    WCClass("WC-0710", "Delivery and haul drivers", "Transport and yard", "High",
            (40_000, 60_000)),
)  # fmt: skip
WC_CLERICAL = "WC-0110"
WC_SALES = "WC-0120"
WC_DRIVERS = "WC-0710"
# The workers who do each sub-industry's own work (a sub-industry's key to class codes).
WC_OPERATIONS: dict[str, tuple[str, ...]] = {
    "alarm_contractors": ("WC-0210",),
    "construction": ("WC-0220",),
    "hvac": ("WC-0230",),
    "golf_courses_golf_facilities_eagle_3sm": ("WC-0310", "WC-0320"),
    "hospitality_non_hotel_restaurant": ("WC-0320",),
    "restaurants": ("WC-0330",),
    "insurance_agents_companies_etc": (),
    "security_brokers": (),
    "trusts": (),
    "commercial_property_owners_non_residential": ("WC-0410",),
    "habitational": ("WC-0420", "WC-0410"),
    "real_estate_owners_and_managers": ("WC-0410",),
    "auto_and_truck_dealers": ("WC-0510", "WC-0520"),
    "equipment_and_party_rental": ("WC-0610",),
    "equipment_dealers": ("WC-0620",),
}
# Our own grouping of the general liability classes, by the owner's segment.
GL_GROUPS: dict[str, str] = {
    "Construction": "Contractors",
    "Hospitality": "Hospitality and venues",
    "Professional Services": "Offices",
    "Real Estate": "Premises and real estate",
    "Retail": "Dealers and rental",
}

# Named insureds beyond the first (depth contract 4.2): words to build them from.
SUBSIDIARY_TAILS = [
    "Holdings", "Properties", "Management", "Services", "Leasing", "Equipment", "Realty",
    "Staffing", "Logistics", "Ventures", "Operations", "Supply",
]  # fmt: skip
AFFILIATE_WORDS = ["Family Partners", "Capital", "Investments", "Enterprises", "Associates"]
TRADING_WORDS = ["Express", "Direct", "Outlet", "Studio", "Depot", "Works"]
SUBSIDIARY_OPERATIONS = [
    "Holds the real estate the first named insured occupies",
    "Leases equipment to the first named insured",
    "Employs the staff of the group",
    "Runs the second location",
    "Manages the group's properties",
    "Owns the group's vehicles",
    "Buys supplies for the group",
]
AFFILIATE_OPERATIONS = [
    "Common ownership with the first named insured",
    "Sister company with the same operations",
    "Holds investments of the owners",
]

# The synthetic sanctions stand-in list (depth contract DP6). Every name, country and
# programme label is invented; nothing here is from, or stands for, a real list.
SANCTIONS: tuple[tuple[str, str, str, str], ...] = (
    # (name, country, programme, listed on)
    ("Karvella Shipping Holdings Ltd.", "Ostravia", "STL-MARITIME", "2019-03-14"),
    ("Brannoc Metals Trading FZE", "Marrekand", "STL-TRADE", "2020-07-02"),
    ("Tervasco Industrial Supply", "Vellmark", "STL-TRADE", "2018-11-20"),
    ("Quillmont Finance House", "Tessaline", "STL-FIN", "2021-01-08"),
    ("Ostrevin Freight Lines", "Ostravia", "STL-MARITIME", "2022-05-17"),
    ("Sudrenne Arms Consortium", "Sudrenne", "STL-ARMS", "2017-09-29"),
    ("Korvath Petrochemical Group", "Korvath", "STL-TRADE", "2020-02-11"),
    ("Vellmark Strategic Investments", "Vellmark", "STL-FIN", "2023-04-03"),
    ("Drezhan Aviation Services", "Marrekand", "STL-ARMS", "2019-08-26"),
    ("Pellastrine Commodities Ltd.", "Tessaline", "STL-TRADE", "2021-10-12"),
    ("Morvanic Telecom Systems", "Korvath", "STL-CYBER", "2022-12-01"),
    ("Halverine Bank of Commerce", "Sudrenne", "STL-FIN", "2018-06-15"),
    ("Ystrava Mining Concern", "Ostravia", "STL-TRADE", "2020-09-30"),
    ("Corvessa Logistics Network", "Marrekand", "STL-MARITIME", "2023-01-19"),
    ("Antheon Defence Holdings", "Vellmark", "STL-ARMS", "2016-04-22"),
    ("Brisolde Capital Partners", "Tessaline", "STL-FIN", "2022-03-08"),
    ("Kestivar Chemical Works", "Korvath", "STL-TRADE", "2019-12-05"),
    ("Navrosk Data Solutions", "Sudrenne", "STL-CYBER", "2024-02-27"),
    ("Tolmerin Shipping Agency", "Ostravia", "STL-MARITIME", "2021-06-21"),
    ("Grevanta Import Export", "Marrekand", "STL-TRADE", "2017-03-16"),
    ("Saveroth Energy Trading", "Korvath", "STL-TRADE", "2023-08-09"),
    ("Ilvassa Precision Components", "Vellmark", "STL-ARMS", "2020-11-13"),
    ("Durnesk Holding Company", "Sudrenne", "STL-FIN", "2018-02-02"),
    ("Merovane Tanker Operations", "Tessaline", "STL-MARITIME", "2022-07-25"),
    ("Varkossian Electronics", "Korvath", "STL-CYBER", "2021-04-30"),
    ("Thessaran Ridge Ventures", "Ostravia", "STL-FIN", "2024-06-18"),
    ("Orsavik Steel Products", "Marrekand", "STL-TRADE", "2019-05-07"),
    ("Calvetra Security Group", "Sudrenne", "STL-ARMS", "2023-10-04"),
    ("Rimvaud Lagoon Fisheries", "Tessaline", "STL-MARITIME", "2020-01-23"),
    ("Zolnar Payment Services", "Vellmark", "STL-CYBER", "2024-09-11"),
)
# The planted near match (DP6): a named insured whose name is close to the first entry.
SANCTIONS_NEAR_MATCH = ("Karvella Shipping Holdings Ltd.", "Karvella Shipping Holding LLC")
