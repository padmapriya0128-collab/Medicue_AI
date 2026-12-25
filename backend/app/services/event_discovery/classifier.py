"""Deterministic Python classification, location parsing, and priority sorting.

Does NOT call Groq or any LLM for event classification.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone

_CAMP_PATTERNS = (
    r"\bmedical camp\b",
    r"\bhealth camp\b",
    r"\bhealth check-?up camp\b",
    r"\beye (screening|check-?up|camp)\b",
    r"\bdental (screening|check-?up|camp)\b",
    r"\bblood donation\b",
    r"\bblood camp\b",
    r"\bdiabetes screening\b",
    r"\bheart health camp\b",
    r"\bcardiac camp\b",
    r"\bvaccination drive\b",
    r"\bimmunization drive\b",
    r"\bcommunity health program(me)?\b",
    r"\bfree medical check-?up\b",
    r"\bscreening camp\b",
    r"\bmega health camp\b",
)

_WORKSHOP_PATTERNS = (
    r"\bworkshop\b",
    r"\bfirst[- ]aid\b",
    r"\bcpr training\b",
    r"\blife support\b",
    r"\bprovider course\b",
    r"\bbls\b",
    r"\bacls\b",
    r"\batls\b",
    r"\bnutrition (and diet )?workshop\b",
    r"\bdiet workshop\b",
    r"\bdiabetes awareness\b",
    r"\bmental health awareness\b",
    r"\bwomen'?s health education\b",
    r"\bpublic health workshop\b",
    r"\bmedical training\b",
    r"\btraining session\b",
    r"\bhands-?on training\b",
    r"\bcapacity building\b",
)

_EVENT_PATTERNS = (
    r"\bconference\b",
    r"\bsummit\b",
    r"\bseminar\b",
    r"\bconclave\b",
    r"\bcme\b",
    r"\bcontinuing medical education\b",
    r"\bmedical exhibition\b",
    r"\bsymposium\b",
    r"\bwebinar\b",
    r"\bcolloquium\b",
    r"\bannual meeting\b",
    r"\bhealthcare event\b",
    r"\bhealth expo\b",
)

_ONLINE_PATTERNS = (
    r"\bwebinar\b",
    r"\bonline\b",
    r"\bvirtual\b",
    r"\bzoom\b",
    r"\bteams meeting\b",
    r"\blink to join\b",
    r"\bgoogle meet\b",
)

_HYBRID_PATTERNS = (
    r"\bhybrid\b",
    r"\bonline and (offline|in-person)\b",
    r"\bin-person and online\b",
)

_FREE_PATTERNS = (
    r"\bfree entry\b",
    r"\bfree of cost\b",
    r"\bfree registration\b",
    r"\bfree participation\b",
    r"\bfree medical camp\b",
    r"\bno registration fee\b",
    r"\badmission is free\b",
    r"\bno fee\b",
    r"\bcomplimentary\b",
    r"\bfree\s+(check-?up|screening|camp)\b",
)

_PAID_PATTERNS = (
    r"\bregistration fee\b",
    r"\b₹\s*\d+",
    r"\brs\.?\s*\d+",
    r"\binr\s*\d+",
    r"\busd\s*\d+",
    r"\b\$\s*\d+",
    r"\bpaid\b",
)

INDIAN_STATES: tuple[str, ...] = (
    "Tamil Nadu",
    "Andhra Pradesh",
    "Arunachal Pradesh",
    "Assam",
    "Bihar",
    "Chhattisgarh",
    "Goa",
    "Gujarat",
    "Haryana",
    "Himachal Pradesh",
    "Jharkhand",
    "Karnataka",
    "Kerala",
    "Madhya Pradesh",
    "Maharashtra",
    "Manipur",
    "Meghalaya",
    "Mizoram",
    "Nagaland",
    "Odisha",
    "Punjab",
    "Rajasthan",
    "Sikkim",
    "Telangana",
    "Tripura",
    "Uttar Pradesh",
    "Uttarakhand",
    "West Bengal",
    "Delhi",
    "New Delhi",
    "Chandigarh",
    "Puducherry",
    "Jammu and Kashmir",
    "Ladakh",
)

CITY_TO_STATE: dict[str, tuple[str, str]] = {
    "coimbatore": ("Coimbatore", "Tamil Nadu"),
    "chennai": ("Chennai", "Tamil Nadu"),
    "madurai": ("Madurai", "Tamil Nadu"),
    "trichy": ("Tiruchirappalli", "Tamil Nadu"),
    "tiruchirappalli": ("Tiruchirappalli", "Tamil Nadu"),
    "salem": ("Salem", "Tamil Nadu"),
    "tirunelveli": ("Tirunelveli", "Tamil Nadu"),
    "erode": ("Erode", "Tamil Nadu"),
    "vellore": ("Vellore", "Tamil Nadu"),
    "bengaluru": ("Bengaluru", "Karnataka"),
    "bangalore": ("Bengaluru", "Karnataka"),
    "mysuru": ("Mysuru", "Karnataka"),
    "hyderabad": ("Hyderabad", "Telangana"),
    "kochi": ("Kochi", "Kerala"),
    "thiruvananthapuram": ("Thiruvananthapuram", "Kerala"),
    "mumbai": ("Mumbai", "Maharashtra"),
    "pune": ("Pune", "Maharashtra"),
    "nagpur": ("Nagpur", "Maharashtra"),
    "new delhi": ("New Delhi", "Delhi"),
    "delhi": ("New Delhi", "Delhi"),
    "kolkata": ("Kolkata", "West Bengal"),
    "jaipur": ("Jaipur", "Rajasthan"),
    "jodhpur": ("Jodhpur", "Rajasthan"),
    "ahmedabad": ("Ahmedabad", "Gujarat"),
    "lucknow": ("Lucknow", "Uttar Pradesh"),
    "bhopal": ("Bhopal", "Madhya Pradesh"),
    "patna": ("Patna", "Bihar"),
    "chandigarh": ("Chandigarh", "Chandigarh"),
    "bhubaneswar": ("Bhubaneswar", "Odisha"),
    "guwahati": ("Guwahati", "Assam"),
    "puducherry": ("Puducherry", "Puducherry"),
}


TRUST_LEVEL_LABELS: dict[str, str] = {
    "official_government": "Listed by official government source",
    "institution": "Published by medical institution",
    "hospital": "Published by hospital",
    "university": "Published by university",
    "ngo": "Published by NGO",
    "public_organization": "Source information needs verification",
    "needs_verification": "Source information needs verification",
}


def trust_label_for_level(trust_level: str | None) -> str:
    """Return an accurate attribution label distinguishing source listing from organization."""
    return TRUST_LEVEL_LABELS.get(
        (trust_level or "").strip().lower(),
        "Source information needs verification",
    )


def classify_event(title: str, description: str = "") -> str | None:
    """Classify an event into medical_camp, health_workshop, or healthcare_event.

    Checks the event title first to avoid misclassifying generic news or programme
    descriptions that happen to mention a healthcare keyword. Returns None when
    the published text does not clearly support a category.
    """
    title_l = (title or "").strip().lower()
    if any(re.search(p, title_l) for p in _CAMP_PATTERNS):
        return "medical_camp"
    if any(re.search(p, title_l) for p in _WORKSHOP_PATTERNS):
        return "health_workshop"
    if any(re.search(p, title_l) for p in _EVENT_PATTERNS):
        return "healthcare_event"

    # Secondary check on description only for explicit multi-word event phrases
    desc_l = (description or "").strip().lower()
    if desc_l and any(
        re.search(p, desc_l)
        for p in (
            r"\bmedical camp\b",
            r"\bhealth check-?up camp\b",
            r"\beye screening camp\b",
            r"\bblood donation camp\b",
            r"\bvaccination drive\b",
        )
    ):
        return "medical_camp"
    if desc_l and any(
        re.search(p, desc_l)
        for p in (
            r"\bhands-?on workshop\b",
            r"\btraining workshop\b",
            r"\bawareness workshop\b",
            r"\bcpr training\b",
            r"\bfirst[- ]aid workshop\b",
        )
    ):
        return "health_workshop"
    return None


def detect_delivery_mode(title: str, description: str = "", location: str = "") -> str:
    """Detect whether an event is online, hybrid, or offline."""
    text = f"{title} {description} {location}".lower()
    if any(re.search(p, text) for p in _HYBRID_PATTERNS):
        return "hybrid"
    if any(re.search(p, text) for p in _ONLINE_PATTERNS):
        return "online"
    return "offline"


def detect_cost_status(title: str, description: str = "") -> tuple[str, str]:
    """Determine cost strictly from explicit published wording.

    Only returns ("free", "FREE") when explicitly confirmed by source text.
    """
    text = f"{title} {description}".lower()
    if any(re.search(p, text) for p in _FREE_PATTERNS):
        return "free", "FREE"
    if any(re.search(p, text) for p in _PAID_PATTERNS):
        return "paid", "Paid (see official page)"
    return "unspecified", "Fee not specified"


def extract_indian_location(
    text: str,
    *,
    delivery_mode: str = "offline",
) -> tuple[str | None, str | None, str]:
    """Extract (city, state, country) from text without inventing missing locations."""
    lowered = text.lower()
    city: str | None = None
    state: str | None = None

    for key, (norm_city, norm_state) in CITY_TO_STATE.items():
        if re.search(rf"\b{re.escape(key)}\b", lowered):
            city = norm_city
            state = norm_state
            break

    if state is None:
        for st in INDIAN_STATES:
            if re.search(rf"\b{re.escape(st.lower())}\b", lowered):
                state = "Delhi" if st == "New Delhi" else st
                if st == "New Delhi" and city is None:
                    city = "New Delhi"
                break

    if delivery_mode == "online" and city is None and state is None:
        return None, None, "Online"

    return city, state, "India"


def location_priority_rank(
    *,
    city: str | None,
    state: str | None,
    delivery_mode: str | None,
) -> int:
    """Sort priority: 0=Coimbatore, 1=Other Tamil Nadu, 2=Other India, 3=Online anywhere."""
    c = (city or "").strip().lower()
    s = (state or "").strip().lower()
    mode = (delivery_mode or "").strip().lower()

    if c == "coimbatore":
        return 0
    if s == "tamil nadu":
        return 1
    if mode == "online" and not s and not c:
        return 3
    if s or c:
        return 2
    if mode == "online":
        return 3
    return 2


def compute_dedupe_key(
    *,
    title: str,
    starts_at: datetime | None,
    organizer: str,
    location: str,
) -> str:
    """Compute a deterministic hash for duplicate event detection."""
    norm_title = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
    norm_org = re.sub(r"[^a-z0-9]+", " ", organizer.lower()).strip()
    norm_loc = re.sub(r"[^a-z0-9]+", " ", location.lower()).strip()
    date_part = starts_at.date().isoformat() if starts_at else "nodate"
    raw = f"{norm_title}|{date_part}|{norm_org}|{norm_loc}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def compute_event_status(
    starts_at: datetime | None,
    ends_at: datetime | None,
    *,
    now: datetime | None = None,
    cancelled: bool = False,
) -> str:
    """Determine lifecycle status strictly from actual start/end timestamps."""
    if cancelled:
        return "cancelled"
    if starts_at is None:
        return "needs_verification"
    current = now or datetime.now(timezone.utc)
    start_utc = starts_at if starts_at.tzinfo else starts_at.replace(tzinfo=timezone.utc)
    end_utc = (
        (ends_at if ends_at.tzinfo else ends_at.replace(tzinfo=timezone.utc))
        if ends_at is not None
        else start_utc
    )
    if end_utc < current:
        return "completed"
    if start_utc <= current <= end_utc:
        return "ongoing"
    return "upcoming"
