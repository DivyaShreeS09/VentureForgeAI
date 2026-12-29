"""The kinds of mapped place the app can look for, and how a business idea maps onto them.

Only ids from CATEGORIES ever reach a map query: the query builder turns an id into fixed
OpenStreetMap tags, so neither the model nor the user can put free text into a query. A
category says what OpenStreetMap tags it (for example amenity=cafe); it does not say whether a
place is a competitor, a customer source or a supplier - that depends on the venture, so the
person (or the assistant, from the idea) chooses the roles.

OpenStreetMap is volunteer-edited: coverage differs between cities, and a missing place may
simply be unmapped.
"""

import re
from collections.abc import Sequence
from typing import Literal, get_args

# id: (label, [(osm key, osm value), ...])
CATEGORIES: dict[str, tuple[str, list[tuple[str, str]]]] = {
    # Food and drink
    "cafe": ("Cafe", [("amenity", "cafe")]),
    "restaurant": ("Restaurant", [("amenity", "restaurant")]),
    "fast_food": ("Fast food", [("amenity", "fast_food")]),
    "bakery": ("Bakery or cake shop", [("shop", "bakery"), ("shop", "pastry")]),
    "confectionery": (
        "Sweet or confectionery shop",
        [("shop", "confectionery"), ("shop", "chocolate")],
    ),
    "tea_shop": ("Tea or juice shop", [("shop", "tea"), ("shop", "beverages")]),
    "caterer": ("Caterer", [("craft", "caterer")]),
    "ice_cream": ("Ice cream", [("amenity", "ice_cream")]),
    "bar_pub": ("Bar or pub", [("amenity", "bar"), ("amenity", "pub")]),
    "food_court": ("Food court", [("amenity", "food_court")]),
    # Shops
    "supermarket": ("Supermarket", [("shop", "supermarket")]),
    "convenience": (
        "Grocery or general store",
        [
            ("shop", "convenience"),
            ("shop", "general"),
            ("shop", "grocery"),
            ("shop", "kiosk"),
            ("shop", "variety_store"),
        ],
    ),
    "butcher": ("Meat or fish shop", [("shop", "butcher"), ("shop", "seafood")]),
    "dairy": ("Dairy shop", [("shop", "dairy")]),
    "jewellery": ("Jewellery shop", [("shop", "jewelry")]),
    "shoes": ("Shoe or bag shop", [("shop", "shoes"), ("shop", "bag")]),
    "furniture": (
        "Furniture or home shop",
        [
            ("shop", "furniture"),
            ("shop", "houseware"),
            ("shop", "interior_decoration"),
            ("shop", "bed"),
        ],
    ),
    "gift_toys": ("Gift or toy shop", [("shop", "gift"), ("shop", "toys")]),
    "sports": ("Sports or bicycle shop", [("shop", "sports"), ("shop", "bicycle")]),
    "pet_shop": ("Pet shop", [("shop", "pet")]),
    "vehicle_dealer": ("Vehicle dealer", [("shop", "car"), ("shop", "motorcycle")]),
    "clothes": ("Clothes shop", [("shop", "clothes")]),
    "electronics": (
        "Electronics or computer shop",
        [("shop", "electronics"), ("shop", "computer"), ("shop", "appliance")],
    ),
    "mobile_phone": ("Mobile phone shop", [("shop", "mobile_phone")]),
    "hardware": (
        "Hardware or building supplies",
        [
            ("shop", "hardware"),
            ("shop", "doityourself"),
            ("shop", "electrical"),
            ("shop", "paint"),
            ("shop", "tiles"),
        ],
    ),
    "stationery": ("Stationery or books", [("shop", "stationery"), ("shop", "books")]),
    "copy_shop": ("Copy and print shop", [("shop", "copyshop")]),
    "florist": ("Florist", [("shop", "florist")]),
    "wholesale": ("Wholesale", [("shop", "wholesale")]),
    "farm_shop": (
        "Farm shop or greengrocer",
        [("shop", "farm"), ("shop", "greengrocer")],
    ),
    "marketplace": ("Market", [("amenity", "marketplace")]),
    "mall": (
        "Mall or department store",
        [("shop", "mall"), ("shop", "department_store")],
    ),
    # Services
    "salon": ("Salon", [("shop", "hairdresser"), ("shop", "beauty")]),
    "laundry": ("Laundry", [("shop", "laundry"), ("shop", "dry_cleaning")]),
    "car_repair": (
        "Vehicle repair",
        [("shop", "car_repair"), ("shop", "motorcycle_repair"), ("shop", "tyres")],
    ),
    "gym": ("Gym or fitness", [("leisure", "fitness_centre")]),
    "bank": ("Bank or ATM", [("amenity", "bank"), ("amenity", "atm")]),
    "coworking": ("Coworking space", [("amenity", "coworking_space")]),
    "tailor": (
        "Tailor",
        [("craft", "tailor"), ("shop", "tailor"), ("craft", "dressmaker")],
    ),
    "photography": ("Photographer", [("shop", "photo"), ("craft", "photographer")]),
    "travel_agency": ("Travel agency", [("shop", "travel_agency")]),
    "optician": ("Optician", [("shop", "optician")]),
    "print_craft": (
        "Printer or workshop",
        [("craft", "printer"), ("craft", "carpenter")],
    ),
    # Education
    "school": ("School", [("amenity", "school")]),
    "college": (
        "College or university",
        [("amenity", "college"), ("amenity", "university")],
    ),
    "kindergarten": ("Kindergarten", [("amenity", "kindergarten")]),
    "library": ("Library", [("amenity", "library")]),
    "tutoring": (
        "Coaching or language school",
        [("amenity", "language_school"), ("amenity", "prep_school")],
    ),
    # Health
    "pharmacy": (
        "Pharmacy or medical shop",
        [("amenity", "pharmacy"), ("shop", "chemist"), ("shop", "medical_supply")],
    ),
    "clinic": ("Clinic or doctor", [("amenity", "clinic"), ("amenity", "doctors")]),
    "hospital": ("Hospital", [("amenity", "hospital")]),
    "dentist": ("Dentist", [("amenity", "dentist")]),
    "veterinary": ("Veterinary", [("amenity", "veterinary")]),
    # Work and commerce
    "office": (
        "Office",
        [("office", "company"), ("office", "government"), ("office", "it")],
    ),
    "industrial": ("Industrial area", [("landuse", "industrial")]),
    "commercial": (
        "Commercial area",
        [("landuse", "commercial"), ("landuse", "retail")],
    ),
    # Living and visiting
    "residential": ("Residential area", [("landuse", "residential")]),
    "apartments": ("Apartment buildings", [("building", "apartments")]),
    "hotel": (
        "Hotel or guest house",
        [("tourism", "hotel"), ("tourism", "guest_house")],
    ),
    "place_of_worship": ("Place of worship", [("amenity", "place_of_worship")]),
    "park": ("Park", [("leisure", "park")]),
    "cinema": ("Cinema or theatre", [("amenity", "cinema"), ("amenity", "theatre")]),
    # Access
    "bus_stop": ("Bus stop", [("highway", "bus_stop")]),
    "rail_station": (
        "Railway or metro station",
        [("railway", "station"), ("railway", "halt")],
    ),
    "parking": ("Parking", [("amenity", "parking")]),
    "fuel": ("Fuel station", [("amenity", "fuel")]),
}

CategoryId = Literal[
    "cafe", "restaurant", "fast_food", "bakery", "confectionery", "tea_shop", "caterer", "ice_cream", "bar_pub", "food_court",
    "supermarket", "convenience", "clothes", "electronics", "mobile_phone", "hardware",
    "stationery", "copy_shop", "florist", "wholesale", "farm_shop", "marketplace", "mall",
    "butcher", "dairy", "jewellery", "shoes", "furniture", "gift_toys", "sports", "pet_shop",
    "vehicle_dealer", "photography", "travel_agency", "optician",
    "salon", "laundry", "car_repair", "gym", "bank", "coworking", "tailor", "print_craft",
    "school", "college", "kindergarten", "library", "tutoring",
    "pharmacy", "clinic", "hospital", "dentist", "veterinary",
    "office", "industrial", "commercial",
    "residential", "apartments", "hotel", "place_of_worship", "park", "cinema",
    "bus_stop", "rail_station", "parking", "fuel",
]  # fmt: skip

# Every (key, value) pair that identifies some category.
OSM_PAIRS = frozenset(pair for _, pairs in CATEGORIES.values() for pair in pairs)

# The same categories in the Overture Maps taxonomy, by the name of its narrowest level.
OVERTURE: dict[str, tuple[str, ...]] = {
    "cafe": ("cafe", "coffee_shop", "tea_room", "cafeteria", "internet_cafe"),
    "fast_food": ("fast_food_restaurant", "food_truck_stand", "sandwich_shop"),
    "bakery": ("bakery", "patisserie_cake_shop", "donut_shop", "cupcake_shop"),
    "confectionery": ("indian_sweets_shop", "candy_store", "chocolatier"),
    "tea_shop": ("smoothie_juice_bar", "bubble_tea_shop"),
    "caterer": ("caterer",),
    "ice_cream": ("ice_cream_shop", "dessert_shop", "frozen_yogurt_shop"),
    "bar_pub": ("bar", "pub", "cocktail_bar", "lounge", "bar_and_grill_restaurant"),
    "food_court": ("food_court",),
    "supermarket": ("supermarket", "warehouse_club_store"),
    "convenience": ("grocery_store", "convenience_store", "specialty_foods_store"),
    "clothes": (
        "clothing_store", "womens_clothing_store", "mens_clothing_store",
        "childrens_clothing_store", "fashion_boutique", "fashion_and_apparel_store",
        "designer_clothing", "bridal_shop", "sportswear_store", "fabric_store",
    ),
    "electronics": ("electronics_store", "computer_store", "appliance_store"),
    "mobile_phone": ("mobile_phone_store", "mobile_phone_repair"),
    "hardware": (
        "hardware_store", "building_supply_store", "paint_store", "lighting_store",
        "home_improvement_store", "tile_store", "electrical_supply_store",
    ),
    "stationery": (
        "bookstore", "office_supply_store", "cards_and_stationery_store",
        "business_office_supplies_and_stationery",
    ),
    "copy_shop": ("printing_service", "t_shirt_printing_service"),
    "florist": ("florist", "flowers_and_gifts_store"),
    "wholesale": ("wholesaler", "wholesale_grocer"),
    "farm_shop": ("produce_store", "organic_grocery_store", "farmers_market"),
    "butcher": ("butcher_shop", "fishmonger", "seafood_market"),
    "dairy": ("dairy_store",),
    "jewellery": ("jewelry_store",),
    "shoes": ("shoe_store", "luggage_store"),
    "furniture": ("furniture_store", "home_goods_store", "mattress_store", "home_decor_store"),
    "gift_toys": ("gift_shop", "toy_store"),
    "sports": ("sporting_goods_store", "bike_store"),
    "pet_shop": ("pet_store", "aquatic_pet_store"),
    "vehicle_dealer": ("auto_dealer", "motorcycle_dealer", "used_auto_dealer"),
    "mall": ("shopping_mall", "department_store"),
    "salon": ("beauty_salon", "hair_salon", "barber", "nail_salon", "hair_stylist", "spa"),
    "laundry": ("laundromat", "dry_cleaning", "laundry_service"),
    "car_repair": (
        "automotive_repair", "motorcycle_repair", "tire_dealer_and_repair", "tire_shop",
        "car_wash", "auto_detailing",
    ),
    "gym": ("gym", "yoga_studio", "martial_arts_club", "fitness_trainer"),
    "bank": ("bank", "bank_or_credit_union", "atm"),
    "coworking": ("coworking_space",),
    "tailor": ("tailor", "sewing_and_alterations"),
    "photography": ("photography_service", "event_photography_service"),
    "travel_agency": ("travel_agent", "tour_operator"),
    "optician": ("eyewear_store", "sunglasses_store"),
    "school": (
        "school", "high_school", "elementary_school", "middle_school", "private_school",
        "public_school",
    ),
    "college": ("college_university", "medical_school"),
    "kindergarten": ("preschool", "day_care_preschool", "montessori_school"),
    "library": ("library",),
    "tutoring": ("tutoring_service", "language_school", "test_preparation", "computer_coaching"),
    "pharmacy": ("pharmacy", "drugstore"),
    "clinic": ("doctors_office", "public_health_clinic", "family_practice", "physical_therapy"),
    "hospital": ("hospital",),
    "dentist": ("dental_clinic", "general_dentistry"),
    "veterinary": ("veterinarian",),
    "office": ("corporate_or_business_office", "software_development", "information_technology_company"),
    "hotel": ("hotel", "guest_house", "lodge", "bed_and_breakfast", "hostel"),
    "cinema": ("movie_theater", "theatre_venue"),
    "fuel": ("gas_station",),
}  # fmt: skip
_FROM_OVERTURE = {name: cid for cid, names in OVERTURE.items() for name in names}

# A shop whose tag is vague ("shop=yes") or whose record says cafe or restaurant can still
# state its trade in its name. Such a match is labelled as a match by name.
_NAME_SAYS = {
    "bakery": re.compile(r"\b(baker(y|ies|s)?|bakes|cakes?|pastr(y|ies))\b", re.I),
    "confectionery": re.compile(r"\b(sweets?|mithai|confectioner(y|s)?)\b", re.I),
    "tea_shop": re.compile(r"\b(tea (stall|shop|point)|juice)\b", re.I),
    "pharmacy": re.compile(r"\b(pharmacy|medicals|chemists?)\b", re.I),
    "salon": re.compile(r"\b(salon|barbers?|beauty parlou?r)\b", re.I),
    "tailor": re.compile(r"\b(tailors?|tailoring)\b", re.I),
    "stationery": re.compile(r"\b(stationer(y|s|ies)|book (shop|store|house))\b", re.I),
}
_FOOD_AMENITIES = {"cafe", "restaurant", "fast_food"}

ROLES = ("competitors", "substitutes", "complements", "demand", "access", "suppliers")
# Places that do not sell the same thing but can take the same spend.
_SUBSTITUTES: dict[str, tuple[str, ...]] = {
    "cafe": ("tea_shop", "bakery", "fast_food", "ice_cream"),
    "restaurant": ("fast_food", "food_court", "caterer"),
    "bakery": ("confectionery", "supermarket"),
    "tea_shop": ("cafe", "ice_cream"),
    "gym": ("park", "sports"),
    "clothes": ("tailor", "mall"),
    "florist": ("gift_toys",),
    "tutoring": ("library",),
    "laundry": (),
}
Role = Literal["competitors", "complements", "demand", "access", "suppliers"]

assert set(get_args(CategoryId)) == set(CATEGORIES), "CategoryId and CATEGORIES differ"

# Words in a business description that point to a category as a direct competitor. This is a
# fallback for when the model is unavailable, not a business classification: an idea that
# matches nothing gets no suggestion and the person chooses.
_COMPETITOR_WORDS: dict[str, tuple[str, ...]] = {
    "cafe": ("cafe", "café", "coffee", "chai"),
    "restaurant": (
        "restaurant",
        "dining",
        "biryani",
        "tiffin",
        "mess",
        "eatery",
        "cloud kitchen",
    ),
    "fast_food": ("fast food", "burger", "pizza", "snack", "street food", "food truck"),
    "bakery": (
        "bakery",
        "bakehouse",
        "cake",
        "bread",
        "pastry",
        "patisserie",
        "dessert",
    ),
    "confectionery": (
        "sweet shop",
        "sweets shop",
        "confectionery",
        "mithai",
        "chocolate",
    ),
    "tea_shop": ("tea shop", "tea stall", "juice", "smoothie"),
    "caterer": ("catering", "caterer"),
    "ice_cream": ("ice cream", "gelato"),
    "supermarket": ("supermarket", "grocery", "kirana"),
    "convenience": ("grocery", "kirana", "general store", "provision store"),
    "butcher": ("butcher", "meat shop", "fish shop", "seafood"),
    "dairy": ("dairy", "milk"),
    "jewellery": ("jewellery", "jewelry", "jewellers"),
    "shoes": ("footwear", "shoe", "handbag"),
    "furniture": ("furniture", "home decor", "lamp"),
    "gift_toys": ("gift shop", "toy"),
    "sports": ("sports shop", "bicycle", "cycle shop"),
    "pet_shop": ("pet shop", "pet store", "pet food"),
    "vehicle_dealer": ("car dealer", "bike showroom", "used car"),
    "photography": ("photography", "photo studio"),
    "travel_agency": ("travel agency", "tour operator"),
    "optician": ("optician", "eyewear", "spectacles"),
    "hardware": ("hardware shop", "hardware store", "building materials"),
    "clothes": (
        "clothing",
        "clothes",
        "garment",
        "apparel",
        "boutique",
        "fashion",
        "saree",
    ),
    "electronics": ("electronics", "gadget"),
    "mobile_phone": ("mobile repair", "phone repair", "phone shop"),
    "stationery": ("stationery", "bookshop", "bookstore", "book store", "book shop"),
    "copy_shop": ("xerox", "photocopy", "printing"),
    "florist": ("flower", "florist"),
    "salon": ("salon", "barber", "beauty", "spa", "makeup"),
    "laundry": ("laundry", "dry clean"),
    "car_repair": ("garage", "vehicle repair", "bike repair", "car wash"),
    "gym": ("gym", "fitness", "yoga", "crossfit"),
    "tutoring": ("tuition", "coaching", "tutoring", "language class", "test prep"),
    "pharmacy": ("pharmacy", "medical store", "chemist"),
    "clinic": ("clinic", "physiotherapy", "diagnostic", "doctor"),
    "dentist": ("dental", "dentist"),
    "veterinary": ("veterinary", "pet clinic", "pet care"),
    "coworking": ("coworking", "co-working", "shared office", "shared workspace"),
    "kindergarten": ("preschool", "play school", "daycare", "day care", "creche"),
    "print_craft": ("carpentry", "wood workshop", "woodwork"),
    "tailor": ("tailor", "stitching", "alteration"),
    "hotel": ("hotel", "homestay", "guest house", "hostel"),
    "farm_shop": ("organic", "vegetable", "farm produce", "greengrocer"),
}

# Words that say who the venture serves, and where those people are.
_CUSTOMER_WORDS: dict[str, tuple[str, ...]] = {
    "school": ("school", "pupil", "parent", "children", "kid"),
    "college": ("college", "university", "campus", "student"),
    "office": ("office", "employee", "corporate", "professional", "freelancer"),
    "hospital": ("hospital", "patient"),
    "hotel": ("tourist", "traveller", "hotel"),
    "industrial": ("factory", "manufacturer", "warehouse"),
}
# The same for the discovery question about customers.
_CUSTOMER_PLACES: dict[str, tuple[str, ...]] = {
    "consumers": ("college", "office", "residential"),
    "businesses": ("office", "commercial"),
    "education": ("school", "college"),
    "government": ("office",),
    "communities": ("residential", "place_of_worship"),
}

# Places that tend to bring customers or serve as a reference point whatever the business.
_DEFAULT_DEMAND = ("college", "office", "residential")
_DEFAULT_ACCESS = ("bus_stop", "rail_station")


def label(category: str) -> str:
    return CATEGORIES[category][0]


def osm_tags(category: str) -> list[tuple[str, str]]:
    return CATEGORIES[category][1]


def classify(tags: dict[str, str]) -> list[str]:
    """Every category an OpenStreetMap element belongs to, from its tags."""
    return [
        cid
        for cid, (_, pairs) in CATEGORIES.items()
        if any(tags.get(k) == v for k, v in pairs)
    ]


def classify_by_name(tags: dict[str, str], known: list[str]) -> list[str]:
    """Further categories a business states in its own name ("Sri Ganga Sweets & Bakery")."""
    if not (tags.get("shop") or tags.get("amenity") in _FOOD_AMENITIES):
        return []
    name = f"{tags.get('name', '')} {tags.get('name:en', '')}"
    return [c for c, rx in _NAME_SAYS.items() if c not in known and rx.search(name)]


def classify_overture(primary: str, hierarchy: list[str], name: str) -> list[str]:
    """Categories of an Overture place, from its taxonomy and then from its name."""
    found = [_FROM_OVERTURE[primary]] if primary in _FROM_OVERTURE else []
    if not found and "restaurant" in hierarchy:
        found = ["restaurant"]
    food = "food_and_drink" in hierarchy
    if food or "shopping" in hierarchy or not hierarchy:
        kind = {"amenity": "cafe"} if food else {"shop": "yes"}
        found += classify_by_name({**kind, "name": name}, found)
    return found


_FOOD_SHOPS = {
    "cafe", "restaurant", "fast_food", "bakery", "confectionery", "tea_shop", "ice_cream",
}  # fmt: skip
_COMPANY = re.compile(
    r"\b(industries|estates?|plantations?|produce company|institute|academy|distributors?|"
    r"exports?|traders|agenc(y|ies)|ltd|limited)\b",
    re.I,
)
_EATS = re.compile(
    r"\b(caf[eé]s?|coffee|restaurants?|bistro|baker(y|ies)|bakes|kitchen|kadai|desk|sweets|"
    r"cakes?|foods)\b",
    re.I,
)


def not_a_shop(ref: str, category: str, name: str) -> bool:
    """A tea company's office is listed under "tea room" by the open business listings. A food
    place whose name says only that it is a company is not one people eat at."""
    return (
        ref.startswith("overture/")
        and category in _FOOD_SHOPS
        and bool(_COMPANY.search(name))
        and not _EATS.search(name)
    )


# Which places tend to share a kind of business's customers, and where its supplies come from.
# General trade knowledge to start from, not a reading of the venture.
_NEIGHBOURS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "cafe": (("coworking", "stationery", "cinema"), ("wholesale", "dairy", "bakery")),
    "restaurant": (
        ("cinema", "hotel", "mall"),
        ("wholesale", "marketplace", "butcher"),
    ),
    "bakery": (("school", "cafe"), ("wholesale", "dairy")),
    "tea_shop": (("bus_stop", "cinema"), ("wholesale", "farm_shop")),
    "gym": (("sports", "park"), ()),
    "salon": (("clothes", "jewellery"), ("wholesale",)),
    "clothes": (("shoes", "jewellery", "mall"), ("wholesale",)),
    "pharmacy": (("clinic", "hospital"), ("wholesale",)),
    "clinic": (("pharmacy",), ()),
    "tutoring": (("stationery", "library"), ()),
    "florist": (("gift_toys", "place_of_worship"), ("wholesale", "marketplace")),
}


def _mentions(text: str, word: str) -> bool:
    stem = f"{re.escape(word[:-1])}(y|ies)" if word.endswith("y") else re.escape(word)
    return re.search(rf"\b{stem}(s|es|ing|ers?)?\b", text) is not None


def _named(text: str, words_of: dict[str, tuple[str, ...]]) -> list[str]:
    return [
        c for c, words in words_of.items() if any(_mentions(text, w) for w in words)
    ]


def suggest_roles(
    description: str,
    customers: Sequence[str] = (),
    software_only: bool = False,
    manufactures: bool = False,
) -> dict[str, list[str]]:
    """A starting choice of categories for a business description, from fixed keywords.

    Competitors are the categories whose words appear in the description. `customers` are the
    founder's discovery answers; without them, customer sources come from the description or
    are generic defaults. Everything is only a suggestion to edit."""
    text = description.casefold()
    named = _named(text, _COMPETITOR_WORDS)
    demand = _named(text, _CUSTOMER_WORDS)
    competitors = named
    if software_only:
        # Booking software for salons sells to salons; it does not compete with them.
        competitors, demand = [], named + demand
    elif "businesses" in customers and "consumers" not in customers:
        # "Crates for bakeries": the kinds after "for" are the clients.
        own = _named(re.split(r"\bfor\b", text, maxsplit=1)[0], _COMPETITOR_WORDS)
        competitors, demand = own, [c for c in named if c not in own] + demand
    for who in customers:
        if not (software_only and who == "consumers"):
            demand += _CUSTOMER_PLACES.get(who, ())
    demand = [c for c in dict.fromkeys(demand) if c not in competitors]
    if not competitors and not demand:
        return {r: [] for r in ROLES}
    beside = [_NEIGHBOURS[c] for c in competitors if c in _NEIGHBOURS]
    taken = {*competitors, *demand}

    def near(which: int) -> list[str]:
        return [
            c
            for c in dict.fromkeys(c for b in beside for c in b[which])
            if c not in taken
        ]

    roles = {
        "competitors": competitors,
        "complements": near(0),
        "demand": demand or list(_DEFAULT_DEMAND),
        "access": [] if software_only else list(_DEFAULT_ACCESS),
        "suppliers": ["wholesale", "industrial"] if manufactures else near(1),
    }
    used = {c for chosen in roles.values() for c in chosen}
    substitutes = (s for c in competitors for s in _SUBSTITUTES.get(c, ()))
    roles["substitutes"] = [s for s in dict.fromkeys(substitutes) if s not in used]
    return roles
