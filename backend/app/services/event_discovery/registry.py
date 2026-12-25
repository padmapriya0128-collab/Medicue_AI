"""Configurable registry of legitimate public Indian healthcare event sources.

Only sources whose automated collection is permitted are enabled.
Sites with prohibited terms (such as Docthub) or blocked robots.txt/API access
are explicitly marked disabled/unsupported rather than bypassed.
"""

from __future__ import annotations

DEFAULT_EVENT_SOURCES: list[dict] = [
    {
        "name": "ICMR Workshops, Conferences & Seminars",
        "base_url": "https://www.icmr.gov.in/workshops-conferences-seminars",
        "source_category": "government_research",
        "geographic_coverage": "All India",
        "source_type": "research_institution",
        "collection_method": "html",
        "allowed_domains": ["icmr.gov.in"],
        "enabled": True,
        "trust_level": "official_government",
        "robots_status": "allowed",
        "usage_restrictions": "robots.txt explicitly allows crawling (User-agent: *, Allow: /).",
    },
    {
        "name": "National Health Mission Tamil Nadu (RSS)",
        "base_url": "https://nhm.tn.gov.in/feed/",
        "source_category": "state_health_department",
        "geographic_coverage": "Tamil Nadu",
        "source_type": "government",
        "collection_method": "rss",
        "allowed_domains": ["nhm.tn.gov.in"],
        "enabled": True,
        "trust_level": "official_government",
        "robots_status": "allowed",
        "usage_restrictions": (
            "robots.txt allows public crawling (disallows only /wp-admin/); official WordPress RSS feed verified HTTP 200. "
            "Strict title-based classification filters out non-event programme news."
        ),
    },
    {
        "name": "AIIMS Rishikesh Latest Events",
        "base_url": "https://aiimsrishikesh.edu.in/a1_1/?page_id=2765",
        "source_category": "government_hospital",
        "geographic_coverage": "Uttarakhand / All India",
        "source_type": "institution",
        "collection_method": "html",
        "allowed_domains": ["aiimsrishikesh.edu.in"],
        "enabled": True,
        "trust_level": "institution",
        "robots_status": "allowed",
        "usage_restrictions": "robots.txt explicitly allows crawling (User-agent: *, Allow: /); dedicated HTML events listing verified HTTP 200.",
    },
    {
        "name": "AIIMS Raipur Workshops & Events",
        "base_url": "https://www.aiimsraipur.edu.in/user/workshop.php",
        "source_category": "government_hospital",
        "geographic_coverage": "Chhattisgarh / All India",
        "source_type": "institution",
        "collection_method": "html",
        "allowed_domains": ["aiimsraipur.edu.in"],
        "enabled": True,
        "trust_level": "institution",
        "robots_status": "allowed",
        "usage_restrictions": "robots.txt returned HTTP 404 (no restrictions published); public HTML workshops table verified HTTP 200.",
    },
    {
        "name": "AIIMS Mangalagiri Upcoming Events",
        "base_url": "https://www.aiimsmangalagiri.edu.in/upcoming-events/",
        "source_category": "government_hospital",
        "geographic_coverage": "Andhra Pradesh / All India",
        "source_type": "institution",
        "collection_method": "html",
        "allowed_domains": ["aiimsmangalagiri.edu.in"],
        "enabled": True,
        "trust_level": "institution",
        "robots_status": "allowed",
        "usage_restrictions": "robots.txt allows public crawling (disallows only /wp-admin/); structured upcoming-events tables verified HTTP 200.",
    },
    {
        "name": "Coimbatore District Announcements (NIC)",
        "base_url": "https://coimbatore.nic.in/notice_category/announcements/",
        "source_category": "district_government",
        "geographic_coverage": "Coimbatore, Tamil Nadu",
        "source_type": "government",
        "collection_method": "html",
        "allowed_domains": ["coimbatore.nic.in"],
        "enabled": True,
        "trust_level": "official_government",
        "robots_status": "allowed",
        "usage_restrictions": (
            "robots.txt returned HTTP 204 (no restrictions); structured HTML announcements table verified HTTP 200. "
            "Strict title-first classification filters out non-health notices."
        ),
    },
    {
        "name": "Christian Medical College (CMC) Vellore Events",
        "base_url": "https://www.cmch-vellore.edu/events/",
        "source_category": "medical_college_hospital",
        "geographic_coverage": "Vellore, Tamil Nadu",
        "source_type": "institution",
        "collection_method": "html",
        "allowed_domains": ["cmch-vellore.edu"],
        "enabled": True,
        "trust_level": "institution",
        "robots_status": "allowed",
        "usage_restrictions": (
            "robots.txt returned HTTP 404 (no restrictions published); public HTML events listing verified HTTP 200 "
            "with structured inner-list cards containing event title, date, and official link/poster."
        ),
    },
    {
        "name": "event.data.gov.in",
        "base_url": "https://event.data.gov.in/",
        "source_category": "open_government_data",
        "geographic_coverage": "All India",
        "source_type": "open_data",
        "collection_method": "json_api",
        "allowed_domains": ["event.data.gov.in"],
        "enabled": False,
        "trust_level": "official_government",
        "robots_status": "restricted",
        "usage_restrictions": (
            "robots.txt returned HTTP 403 and /wp-json/wp/v2/posts returned HTTP 401 "
            "during verification; disabled pending confirmed public feed/API access."
        ),
    },
    {
        "name": "Ministry of Health and Family Welfare (MoHFW)",
        "base_url": "https://www.mohfw.gov.in/",
        "source_category": "government_health",
        "geographic_coverage": "All India",
        "source_type": "government",
        "collection_method": "html",
        "allowed_domains": ["mohfw.gov.in"],
        "enabled": False,
        "trust_level": "official_government",
        "robots_status": "blocked",
        "usage_restrictions": (
            "robots.txt returned HTTP 403 to non-browser clients during verification; "
            "not crawled to respect access restrictions."
        ),
    },
    {
        "name": "KMCH Coimbatore",
        "base_url": "https://www.kmchhospitals.com/",
        "source_category": "hospital",
        "geographic_coverage": "Coimbatore, Tamil Nadu",
        "source_type": "hospital",
        "collection_method": "html",
        "allowed_domains": ["kmchhospitals.com"],
        "enabled": False,
        "trust_level": "hospital",
        "robots_status": "blocked",
        "usage_restrictions": (
            "robots.txt and homepage both returned HTTP 403 during verification; "
            "not crawled to respect access restrictions."
        ),
    },
    {
        "name": "PGIMER Chandigarh",
        "base_url": "https://pgimer.edu.in/",
        "source_category": "government_hospital",
        "geographic_coverage": "Chandigarh / All India",
        "source_type": "institution",
        "collection_method": "html",
        "allowed_domains": ["pgimer.edu.in"],
        "enabled": False,
        "trust_level": "institution",
        "robots_status": "unreachable",
        "usage_restrictions": "Connection error during live verification; disabled pending reliable network access.",
    },
    {
        "name": "AIIMS New Delhi Events",
        "base_url": "https://www.aiims.edu/",
        "source_category": "government_hospital",
        "geographic_coverage": "All India",
        "source_type": "hospital",
        "collection_method": "html",
        "allowed_domains": ["aiims.edu"],
        "enabled": False,
        "trust_level": "institution",
        "robots_status": "unchecked",
        "usage_restrictions": (
            "robots.txt returned HTTP 404; adapter not yet verified against a dedicated "
            "public event feed."
        ),
    },
    {
        "name": "National Health Mission (NHM)",
        "base_url": "https://nhm.gov.in/",
        "source_category": "government_health",
        "geographic_coverage": "All India",
        "source_type": "government",
        "collection_method": "html",
        "allowed_domains": ["nhm.gov.in"],
        "enabled": False,
        "trust_level": "official_government",
        "robots_status": "unchecked",
        "usage_restrictions": (
            "Pending robots.txt review and structured public feed confirmation."
        ),
    },
    {
        "name": "Tamil Nadu Health & Family Welfare Department",
        "base_url": "https://tnhealth.tn.gov.in/",
        "source_category": "state_health_department",
        "geographic_coverage": "Tamil Nadu",
        "source_type": "government",
        "collection_method": "html",
        "allowed_domains": ["tnhealth.tn.gov.in"],
        "enabled": False,
        "trust_level": "official_government",
        "robots_status": "allowed",
        "usage_restrictions": (
            "robots.txt allows crawling except /cgi-bin/ and /tmp/, but no structured public "
            "event/medical-camp listing or RSS feed was detected on the main portal."
        ),
    },
]
