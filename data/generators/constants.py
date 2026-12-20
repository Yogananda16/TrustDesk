"""Fixed lists the generator draws from. Everything here is fictional or generic."""

from datetime import date

# A fixed "today" so the same seed gives the same data on any day.
REFERENCE_DATE = date(2025, 12, 31)
FIRST_GIFT_DATE = date(2015, 1, 1)
EVENT_START = date(2018, 1, 1)

NICKNAMES = {
    "Alexander": ["Alex", "Xander"],
    "Christopher": ["Chris"],
    "Daniel": ["Dan", "Danny"],
    "Deborah": ["Debbie", "Deb"],
    "Elizabeth": ["Liz", "Beth"],
    "James": ["Jim", "Jimmy"],
    "Jennifer": ["Jen", "Jenny"],
    "Joseph": ["Joe"],
    "Katherine": ["Kate", "Katie"],
    "Margaret": ["Peggy", "Maggie"],
    "Matthew": ["Matt"],
    "Michael": ["Mike"],
    "Patricia": ["Pat", "Patty"],
    "Richard": ["Rick", "Dick"],
    "Robert": ["Bob", "Rob"],
    "Samuel": ["Sam"],
    "Stephen": ["Steve"],
    "Susan": ["Sue"],
    "Thomas": ["Tom"],
    "William": ["Bill", "Will"],
}

# (school, degrees). Generic names, not any real university's schools.
SCHOOLS = [
    ("College of Arts and Sciences", ["BA", "BS"]),
    ("School of Engineering", ["BS", "MS", "PhD"]),
    ("School of Business", ["MBA", "BS"]),
    ("School of Law", ["JD"]),
    ("School of Nursing", ["BSN", "MSN"]),
    ("School of Public Health", ["MPH"]),
]
SCHOOL_WEIGHTS = [45, 18, 14, 8, 8, 7]

EMAIL_DOMAINS = ["example.com", "example.org", "example.net"]
AREA_CODES = ["203", "212", "312", "415", "617", "860", "917"]

FUNDS = ["Annual Fund", "Scholarship Fund", "Library Fund", "Athletics Fund", "Capital Campaign"]
FUND_WEIGHTS = [50, 20, 10, 10, 10]
APPEALS = ["Year-End Appeal", "Spring Phonathon", "Reunion Campaign", "Giving Day", None]
GIFT_TIERS_DOLLARS = [25, 50, 100, 250, 500, 1000, 2500, 5000, 10000]
GIFT_TIER_WEIGHTS = [20, 22, 22, 15, 9, 6, 3, 2, 1]

EVENT_TYPES = ["Reunion", "Homecoming", "Networking", "Career Panel", "Giving Day", "Lecture"]
EVENT_CITIES = ["New Haven", "New York", "Boston", "Chicago", "San Francisco", "Hartford"]

STAFF = [
    ("admin", 1),
    ("data_steward", 2),
    ("gift_officer", 5),
    ("student_caller", 4),
]

DUPLICATE_KINDS = [
    "nickname",
    "typo",
    "email_change",
    "moved",
    "name_change",
    "missing_fields",
]
