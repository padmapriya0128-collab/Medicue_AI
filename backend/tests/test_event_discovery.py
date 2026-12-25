"""Fixture-based tests for the automated India-wide healthcare event discovery system.

No test in this module makes live requests to third-party websites.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import select

from app.core.security import hash_password
from app.models.user import (
    CommunityProgram,
    EventCollectionRun,
    EventSource,
    EventSourceLink,
    User,
)
from app.services.event_discovery.classifier import (
    classify_event,
    compute_event_status,
    detect_cost_status,
    detect_delivery_mode,
    location_priority_rank,
)
from app.services.event_discovery.collector import collect_source_events
from app.services.event_discovery.extractors import (
    DiscoveredEvent,
    parse_atom_feed,
    parse_icmr_events_html,
    parse_ics_feed,
    parse_indian_datetime,
    parse_json_feed,
    parse_rss_feed,
)
from app.services.event_discovery.security import (
    UnsafeUrlError,
    safe_external_url,
    validate_redirect_url,
    validate_safe_url,
)

IST = ZoneInfo("Asia/Kolkata")


def _make_user(db_session, email: str, role: str, full_name: str, password: str = "Password123") -> User:
    user = User(
        id=uuid.uuid4(),
        email=email,
        password_hash=hash_password(password),
        role=role,
        full_name=full_name,
        is_active=True,
    )
    db_session.add(user)
    return user


async def _login(client, role: str, email: str, password: str = "Password123"):
    resp = await client.post(f"/{role}/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text


def _make_source(
    db_session,
    *,
    name: str,
    base_url: str = "https://www.icmr.gov.in/workshops-conferences-seminars",
    collection_method: str = "html",
    allowed_domains: list[str] | None = None,
    trust_level: str = "official_government",
    enabled: bool = True,
) -> EventSource:
    src = EventSource(
        id=uuid.uuid4(),
        name=name,
        base_url=base_url,
        source_category="Government Research Council",
        geographic_coverage="All India",
        source_type="government",
        collection_method=collection_method,
        allowed_domains=allowed_domains or ["icmr.gov.in", "www.icmr.gov.in"],
        enabled=enabled,
        trust_level=trust_level,
        robots_status="allowed",
    )
    db_session.add(src)
    return src


# ---------------- 1-5: Extractors (recorded fixtures) ----------------


def test_parse_rss_event_extraction():
    rss = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0">
      <channel>
        <title>Public Health Feed</title>
        <item>
          <title>Free Medical Camp in Coimbatore</title>
          <link>https://example.org/events/coimbatore-camp</link>
          <description><![CDATA[<p>Free eye screening camp March 10-12, 2027.</p><script>alert(1)</script>]]></description>
          <pubDate>Tue, 01 Dec 2026 09:00:00 +0530</pubDate>
          <guid>rss-camp-1</guid>
        </item>
      </channel>
    </rss>"""
    events = parse_rss_feed(rss, organizer="TN Health", base_url="https://example.org/feed.xml")
    assert len(events) == 1
    ev = events[0]
    assert ev.title == "Free Medical Camp in Coimbatore"
    assert ev.source_url == "https://example.org/events/coimbatore-camp"
    assert "<script>" not in ev.description
    assert "alert(1)" not in ev.description
    assert ev.starts_at is not None and ev.ends_at is not None
    assert ev.published_at is not None
    assert ev.external_id == "rss-camp-1"


def test_parse_atom_event_extraction():
    atom = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <title>Health Workshops</title>
      <entry>
        <id>urn:event:atom-1</id>
        <title>CPR Training Workshop</title>
        <link rel="alternate" href="/workshops/cpr-2027" />
        <summary>Hands-on training April 5-6, 2027 in Chennai.</summary>
        <published>2026-12-01T10:00:00+05:30</published>
      </entry>
    </feed>"""
    events = parse_atom_feed(atom, organizer="Medical College", base_url="https://example.edu/atom.xml")
    assert len(events) == 1
    ev = events[0]
    assert ev.title == "CPR Training Workshop"
    assert ev.source_url == "https://example.edu/workshops/cpr-2027"
    assert ev.external_id == "urn:event:atom-1"
    assert ev.starts_at is not None


def test_parse_json_event_extraction():
    payload = {
        "events": [
            {
                "id": 42,
                "title": "National Cardiology Summit 2027",
                "description": "Annual medical conference on cardiac care.",
                "organizer": "Indian Heart Institute",
                "url": "https://heart.org.in/summit-2027",
                "registrationUrl": "javascript:alert(1)",
                "startDate": "2027-05-10",
                "endDate": "2027-05-12",
                "city": "Bengaluru",
                "state": "Karnataka",
            }
        ]
    }
    events = parse_json_feed(payload, organizer="Fallback Org", base_url="https://heart.org.in/api")
    assert len(events) == 1
    ev = events[0]
    assert ev.title == "National Cardiology Summit 2027"
    assert ev.organizer == "Indian Heart Institute"
    assert ev.registration_url is None  # unsafe javascript: URL stripped
    assert ev.city == "Bengaluru"
    assert ev.state == "Karnataka"
    assert ev.starts_at is not None


def test_parse_ics_event_extraction():
    ics = "\r\n".join(
        [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "BEGIN:VEVENT",
            "UID:ics-001@example.org",
            "SUMMARY:Diabetes Awareness Workshop",
            "DESCRIPTION:Public health workshop\\nNo registration fee.",
            "LOCATION:Coimbatore, Tamil Nadu",
            "DTSTART:20270615T093000Z",
            "DTEND:20270615T123000Z",
            "URL:https://example.org/diabetes-workshop",
            "END:VEVENT",
            "BEGIN:VEVENT",
            "UID:ics-002@example.org",
            "SUMMARY:Cancelled Health Camp",
            "DTSTART:20270620T090000Z",
            "STATUS:CANCELLED",
            "END:VEVENT",
            "END:VCALENDAR",
        ]
    )
    events = parse_ics_feed(ics, organizer="City Hospital", base_url="https://example.org/calendar.ics")
    assert len(events) == 2
    assert events[0].title == "Diabetes Awareness Workshop"
    assert events[0].cancelled is False
    assert events[0].external_id == "ics-001@example.org"
    assert events[1].cancelled is True


def test_parse_icmr_permitted_html_fixture():
    html = """
    <html><body>
      <table>
        <thead><tr><th>S.No</th><th>Title</th><th>Start Date</th><th>End Date</th><th>Details</th></tr></thead>
        <tbody>
          <tr>
            <td>1</td>
            <td>South Asian Cochrane Conclave (February 3-5, 2027) https://cochranesouthasianconclave2027.com</td>
            <td></td>
            <td></td>
            <td><a href="/assets/conclave-2027.pdf">View Flyer</a></td>
          </tr>
          <tr>
            <td>2</td>
            <td>Bibliometrix Analysis Workshop Series</td>
            <td>27-11-2026</td>
            <td>27-11-2026</td>
            <td><a href="/assets/bibliometrix.pdf">PDF</a></td>
          </tr>
        </tbody>
      </table>
    </body></html>
    """
    events = parse_icmr_events_html(html, base_url="https://www.icmr.gov.in/workshops-conferences-seminars")
    assert len(events) == 2
    conclave = events[0]
    assert "South Asian Cochrane Conclave" in conclave.title
    assert conclave.official_event_url == "https://cochranesouthasianconclave2027.com"
    assert conclave.source_url == "https://www.icmr.gov.in/assets/conclave-2027.pdf"
    assert conclave.starts_at is not None and conclave.starts_at.astimezone(IST).year == 2027
    assert conclave.ends_at is not None and conclave.ends_at.astimezone(IST).day == 5

    workshop = events[1]
    assert workshop.title == "Bibliometrix Analysis Workshop Series"
    assert workshop.starts_at is not None


# ---------------- 6-8: Classification ----------------


def test_classification_medical_camp():
    assert classify_event("Mega Eye Screening Camp", "Free check-up for seniors") == "medical_camp"
    assert classify_event("Blood Donation Drive", "Community blood camp at Town Hall") == "medical_camp"


def test_classification_health_workshop():
    assert classify_event("First-Aid and CPR Training", "Hands-on training session") == "health_workshop"
    assert classify_event("Mental Health Awareness Workshop", "For college students") == "health_workshop"


def test_classification_healthcare_event():
    assert classify_event("South Asian Cochrane Conclave", "Research conference") == "healthcare_event"
    assert classify_event("INTENT Academic Webinar: Clinical Trials", "") == "healthcare_event"
    assert classify_event("Office Holiday Notice", "Closed for maintenance") is None


# ---------------- 9-12: Dates, statuses, fees, invalid links ----------------


def test_indian_date_and_timezone_handling():
    dt = parse_indian_datetime("2027-02-03")
    assert dt is not None
    assert dt.tzinfo == timezone.utc
    local = dt.astimezone(IST)
    assert (local.year, local.month, local.day, local.hour) == (2027, 2, 3, 9)
    assert parse_indian_datetime("") is None
    assert parse_indian_datetime("not-a-date") is None


def test_past_and_future_event_status_validation():
    now = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)
    assert compute_event_status(now + timedelta(days=5), now + timedelta(days=6), now=now) == "upcoming"
    assert compute_event_status(now - timedelta(hours=1), now + timedelta(hours=2), now=now) == "ongoing"
    assert compute_event_status(now - timedelta(days=3), now - timedelta(days=2), now=now) == "completed"
    assert compute_event_status(None, None, now=now) == "needs_verification"
    assert compute_event_status(now + timedelta(days=5), None, now=now, cancelled=True) == "cancelled"


def test_free_paid_and_unspecified_fee_handling():
    assert detect_cost_status("Free Medical Camp", "No registration fee") == ("free", "FREE")
    assert detect_cost_status("National Conference", "Registration fee Rs. 1500") == (
        "paid",
        "Paid (see official page)",
    )
    assert detect_cost_status("Medical Seminar", "Open to clinicians") == (
        "unspecified",
        "Fee not specified",
    )


def test_invalid_or_missing_registration_links():
    assert safe_external_url(None) is None
    assert safe_external_url("") is None
    assert safe_external_url("javascript:alert(1)") is None
    assert safe_external_url("ftp://example.org/file") is None
    assert safe_external_url("http://127.0.0.1/admin") is None
    assert safe_external_url("https://example.org/register") == "https://example.org/register"


# ---------------- 13-17: Dedupe, updates, multi-source, outage, idempotency ----------------


@pytest.mark.asyncio
async def test_duplicate_prevention_and_idempotent_collection(db_session):
    source = _make_source(db_session, name="ICMR Test Fixture")
    await db_session.commit()

    future_html = """
    <table><tr>
      <td>1</td>
      <td>Future Health Conference (March 10-12, 2027) https://example.org/conf2027</td>
      <td></td><td></td>
      <td><a href="/assets/conf2027.pdf">Flyer</a></td>
    </tr></table>
    """
    mock_fetch = AsyncMock(return_value=(200, future_html, {"ETag": '"v1"'}))
    with patch("app.services.event_discovery.collector._fetch_with_safety", mock_fetch):
        run1 = await collect_source_events(db_session, source)
        run2 = await collect_source_events(db_session, source, bypass_cache=True)

    assert run1.status == "success"
    assert run1.events_created == 1
    assert run2.status == "success"
    assert run2.events_created == 0

    programs = (await db_session.execute(select(CommunityProgram))).scalars().all()
    assert len(programs) == 1


@pytest.mark.asyncio
async def test_updating_existing_event_and_multiple_source_attribution(db_session):
    src_a = _make_source(
        db_session,
        name="Org Feed A",
        base_url="https://org-a.example.org/events",
        allowed_domains=["org-a.example.org"],
        trust_level="public_organization",
    )
    src_b = _make_source(
        db_session,
        name="ICMR Official B",
        base_url="https://www.icmr.gov.in/workshops-conferences-seminars",
        allowed_domains=["icmr.gov.in", "www.icmr.gov.in"],
        trust_level="official_government",
    )
    await db_session.commit()

    ev_a = DiscoveredEvent(
        title="India Diabetes Screening Camp",
        description="Short desc",
        organizer="Health Trust",
        source_url="https://org-a.example.org/diabetes-camp",
        official_event_url="https://shared.example.org/diabetes-camp",
        starts_at=datetime(2027, 4, 15, 3, 30, tzinfo=timezone.utc),
        ends_at=datetime(2027, 4, 15, 11, 30, tzinfo=timezone.utc),
        city=None,
        state=None,
    )
    ev_b = DiscoveredEvent(
        title="India Diabetes Screening Camp",
        description="Detailed free medical camp description with full screening info in Coimbatore.",
        organizer="Health Trust",
        source_url="https://www.icmr.gov.in/diabetes-camp",
        official_event_url="https://shared.example.org/diabetes-camp?utm_source=icmr",
        registration_url="https://shared.example.org/register",
        starts_at=datetime(2027, 4, 15, 3, 30, tzinfo=timezone.utc),
        ends_at=datetime(2027, 4, 15, 11, 30, tzinfo=timezone.utc),
        city="Coimbatore",
        state="Tamil Nadu",
    )

    with (
        patch("app.services.event_discovery.collector._fetch_with_safety", AsyncMock(return_value=(200, "x", {}))),
        patch("app.services.event_discovery.collector.extract_events_for_source", return_value=[ev_a]),
    ):
        run_a = await collect_source_events(db_session, src_a)
    with (
        patch("app.services.event_discovery.collector._fetch_with_safety", AsyncMock(return_value=(200, "x", {}))),
        patch("app.services.event_discovery.collector.extract_events_for_source", return_value=[ev_b]),
    ):
        run_b = await collect_source_events(db_session, src_b)

    assert run_a.events_created == 1
    assert run_b.events_created == 0
    assert run_b.events_updated == 1

    program = (await db_session.execute(select(CommunityProgram))).scalar_one()
    assert program.city == "Coimbatore"
    assert program.state == "Tamil Nadu"
    assert program.trust_level == "official_government"
    assert program.registration_url == "https://shared.example.org/register"
    assert program.cost_status == "free"
    assert program.cost_label == "FREE"

    links = (await db_session.execute(select(EventSourceLink))).scalars().all()
    assert len(links) == 2
    assert {l.source_url for l in links} == {
        "https://org-a.example.org/diabetes-camp",
        "https://www.icmr.gov.in/diabetes-camp",
    }


@pytest.mark.asyncio
async def test_source_outage_handling_records_failed_run(db_session):
    source = _make_source(db_session, name="Down Source")
    await db_session.commit()

    failing_fetch = AsyncMock(side_effect=httpx.ConnectError("Network unreachable"))
    with patch("app.services.event_discovery.collector._fetch_with_safety", failing_fetch):
        run = await collect_source_events(db_session, source)

    assert run.status == "failed"
    assert "ConnectError" in (run.error_message or "")
    refreshed_src = (
        await db_session.execute(select(EventSource).where(EventSource.id == source.id))
    ).scalar_one()
    assert refreshed_src.last_error is not None
    runs = (await db_session.execute(select(EventCollectionRun))).scalars().all()
    assert len(runs) == 1


# ---------------- 18-19: API filtering, priority sorting, admin auth ----------------


@pytest.mark.asyncio
async def test_patient_api_filtering_and_location_priority(client, db_session):
    _make_user(db_session, "pat@example.com", "patient", "Patient User")
    now = datetime.now(timezone.utc)
    common = dict(
        program_type="healthcare_event",
        organizer="Public Org",
        description="Healthcare conference",
        starts_at=now + timedelta(days=20),
        ends_at=now + timedelta(days=21),
        status="upcoming",
        is_discovered=True,
    )
    db_session.add_all(
        [
            CommunityProgram(
                id=uuid.uuid4(), title="Online Global Webinar", location="Online",
                city=None, state=None, delivery_mode="online", cost_status="free", cost_label="FREE", **common,
            ),
            CommunityProgram(
                id=uuid.uuid4(), title="Delhi Summit", location="New Delhi",
                city="New Delhi", state="Delhi", delivery_mode="offline", cost_status="paid", cost_label="Paid", **common,
            ),
            CommunityProgram(
                id=uuid.uuid4(), title="Chennai Conclave", location="Chennai, Tamil Nadu",
                city="Chennai", state="Tamil Nadu", delivery_mode="offline", cost_status="unspecified", **common,
            ),
            CommunityProgram(
                id=uuid.uuid4(), title="Coimbatore Health Expo", location="Coimbatore, Tamil Nadu",
                city="Coimbatore", state="Tamil Nadu", delivery_mode="offline", cost_status="free", cost_label="FREE", **common,
            ),
        ]
    )
    await db_session.commit()
    await _login(client, "patient", "pat@example.com")

    all_resp = await client.get("/patient/community/events")
    assert all_resp.status_code == 200
    assert [e["title"] for e in all_resp.json()] == [
        "Coimbatore Health Expo",
        "Chennai Conclave",
        "Delhi Summit",
        "Online Global Webinar",
    ]
    assert all_resp.headers.get("x-total-count") == "4"

    online_resp = await client.get("/patient/community/events?mode=online")
    assert online_resp.status_code == 200
    assert [e["title"] for e in online_resp.json()] == ["Online Global Webinar"]

    free_resp = await client.get("/patient/community/events?cost=free")
    assert free_resp.status_code == 200
    assert {e["title"] for e in free_resp.json()} == {"Coimbatore Health Expo", "Online Global Webinar"}

    assert location_priority_rank(city="Coimbatore", state="Tamil Nadu", delivery_mode="offline") == 0
    assert location_priority_rank(city="Chennai", state="Tamil Nadu", delivery_mode="offline") == 1
    assert location_priority_rank(city="New Delhi", state="Delhi", delivery_mode="offline") == 2
    assert location_priority_rank(city=None, state=None, delivery_mode="online") == 3
    assert detect_delivery_mode("Online Webinar on Nutrition") == "online"


@pytest.mark.asyncio
async def test_admin_event_source_endpoints_require_privileged_role(client, db_session):
    _make_user(db_session, "pat@example.com", "patient", "Patient User")
    _make_user(db_session, "doc@example.com", "doctor", "Dr. Admin", password="SecurePass123")
    await db_session.commit()

    # Unauthenticated -> 401
    assert (await client.get("/admin/event-sources")).status_code == 401
    assert (await client.post("/admin/event-sources/sync")).status_code == 401

    # Patient -> 403
    await _login(client, "patient", "pat@example.com")
    assert (await client.get("/admin/event-sources")).status_code == 403
    assert (await client.get("/admin/event-collection-runs")).status_code == 403
    assert (await client.post("/admin/event-sources/sync")).status_code == 403

    # Doctor (admin role in current auth model) -> 200
    await _login(client, "doctor", "doc@example.com", password="SecurePass123")
    sources_resp = await client.get("/admin/event-sources")
    assert sources_resp.status_code == 200
    names = [s["name"] for s in sources_resp.json()]
    assert any("ICMR" in n for n in names)

    runs_resp = await client.get("/admin/event-collection-runs")
    assert runs_resp.status_code == 200


# ---------------- 20: SSRF & unsafe URL blocking ----------------


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://localhost:8000/internal",
        "http://127.0.0.1/secret",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/admin",
        "http://192.168.1.5/",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "https://user:pass@www.icmr.gov.in/",
        "https://evil.example.com/steal",
    ],
)
def test_ssrf_and_unsafe_urls_are_blocked(bad_url: str):
    with pytest.raises(UnsafeUrlError):
        validate_safe_url(bad_url, allowed_domains=["icmr.gov.in", "www.icmr.gov.in"])


def test_redirect_to_disallowed_or_private_host_is_blocked():
    with pytest.raises(UnsafeUrlError):
        validate_redirect_url(
            "https://www.icmr.gov.in/workshops-conferences-seminars",
            "http://127.0.0.1:8080/internal",
            allowed_domains=["icmr.gov.in", "www.icmr.gov.in"],
        )
    with pytest.raises(UnsafeUrlError):
        validate_redirect_url(
            "https://www.icmr.gov.in/workshops-conferences-seminars",
            "https://evil.example.com/phish",
            allowed_domains=["icmr.gov.in", "www.icmr.gov.in"],
        )
    allowed = validate_redirect_url(
        "https://www.icmr.gov.in/workshops",
        "/workshops-conferences-seminars",
        allowed_domains=["icmr.gov.in", "www.icmr.gov.in"],
    )
    assert allowed == "https://www.icmr.gov.in/workshops-conferences-seminars"


# ---------------- Phase 2: Additional verified adapters & trust labels ----------------


def test_parse_aiims_rishikesh_events_html_fixture():
    from app.services.event_discovery.extractors import parse_aiims_rishikesh_events_html

    html = """
    <html><body>
      <ul>
        <li>18, Jun 2026 <a href="/docs/yoga-conf-2026.pdf">National Conference on Yoga for Healthy Aging</a></li>
        <li>13, Mar 2025 <a href="/docs/cme-blood.pdf">CME Patient Blood Management on 11 July 2025</a></li>
      </ul>
    </body></html>
    """
    events = parse_aiims_rishikesh_events_html(
        html, base_url="https://aiimsrishikesh.edu.in/a1_1/?page_id=2765"
    )
    assert len(events) == 2
    assert events[0].organizer == "AIIMS Rishikesh"
    assert events[0].city == "Rishikesh"
    assert events[0].state == "Uttarakhand"
    assert events[0].published_at is not None
    assert events[0].starts_at is None
    assert events[1].starts_at is not None


def test_parse_aiims_raipur_workshops_html_fixture():
    from app.services.event_discovery.extractors import parse_aiims_raipur_workshops_html

    html = """
    <html><body>
      <table>
        <thead><tr><th>Sr.No</th><th>Title</th><th>File</th><th>Event date</th></tr></thead>
        <tbody>
          <tr>
            <td>1</td>
            <td>Faculty Development Workshop on Grant Writing</td>
            <td><a href="/uploads/workshop1.pdf">Download PDF</a></td>
            <td>04/24/2025</td>
          </tr>
        </tbody>
      </table>
    </body></html>
    """
    events = parse_aiims_raipur_workshops_html(
        html, base_url="https://www.aiimsraipur.edu.in/user/workshop.php"
    )
    assert len(events) == 1
    assert events[0].organizer == "AIIMS Raipur"
    assert events[0].city == "Raipur"
    assert events[0].state == "Chhattisgarh"
    assert events[0].starts_at is not None


def test_parse_aiims_mangalagiri_events_html_fixture():
    from app.services.event_discovery.extractors import parse_aiims_mangalagiri_events_html

    html = """
    <html><body>
      <table>
        <thead><tr><th>Sl No.</th><th>Name</th><th>Start Date</th><th>End Date</th><th>Brochure</th></tr></thead>
        <tbody>
          <tr>
            <td>1</td>
            <td>National Cardiology CME 2027</td>
            <td>2027-03-10</td>
            <td>2027-03-12</td>
            <td><a href="/brochures/cardio.pdf">PDF</a></td>
          </tr>
        </tbody>
      </table>
    </body></html>
    """
    events = parse_aiims_mangalagiri_events_html(
        html, base_url="https://www.aiimsmangalagiri.edu.in/upcoming-events/"
    )
    assert len(events) == 1
    assert events[0].organizer == "AIIMS Mangalagiri"
    assert events[0].city == "Mangalagiri"
    assert events[0].state == "Andhra Pradesh"
    assert events[0].starts_at is not None and events[0].ends_at is not None


def test_title_first_classification_avoids_generic_news_false_positives():
    # Generic programme/news posts from NHM-TN RSS must NOT be misclassified
    assert classify_event("Hand Book Of Poision Management", "Guide for healthcare conference readers") is None
    assert classify_event("Medical Building Inauguration", "Overview of national health seminar") is None
    # Explicit camp/workshop in description still works
    assert classify_event("Community Outreach Day", "Free eye screening camp for rural families.") == "medical_camp"


def test_trust_labels_separate_discovery_source_from_organizer():
    from app.services.event_discovery.classifier import trust_label_for_level

    assert trust_label_for_level("official_government") == "Listed by official government source"
    assert trust_label_for_level("hospital") == "Published by hospital"
    assert trust_label_for_level("university") == "Published by university"
    assert trust_label_for_level("ngo") == "Published by NGO"
    assert trust_label_for_level("institution") == "Published by medical institution"
    assert trust_label_for_level("public_organization") == "Source information needs verification"
    assert trust_label_for_level(None) == "Source information needs verification"


# ---------------- Phase 3: Publication vs event date audit & Coimbatore NIC ----------------


def test_aiims_rishikesh_separates_publication_date_from_event_date():
    from app.services.event_discovery.extractors import parse_aiims_rishikesh_events_html

    html = """
    <html><body>
      <ul>
        <li>13, Mar 2025 <a href="/docs/cme-blood.pdf">CME Patient Blood Management on 11 July 2025</a></li>
        <li>23, Jul 2024 <a href="/docs/lung-conf.pdf">National Lung Cancer Conference on 5 – 6 October 2024</a></li>
        <li>18, Jun 2026 <a href="/docs/no-event-date.pdf">National Conference on Yoga for Healthy Aging</a></li>
      </ul>
    </body></html>
    """
    events = parse_aiims_rishikesh_events_html(
        html, base_url="https://aiimsrishikesh.edu.in/a1_1/?page_id=2765"
    )
    assert len(events) == 3

    # Event 1: event date is July 11, 2025; publication date is Mar 13, 2025
    assert events[0].published_at is not None and events[0].published_at.astimezone(IST).month == 3
    assert events[0].starts_at is not None
    assert (events[0].starts_at.astimezone(IST).year, events[0].starts_at.astimezone(IST).month, events[0].starts_at.astimezone(IST).day) == (2025, 7, 11)

    # Event 2: event date range is Oct 5-6, 2024; publication date is Jul 23, 2024
    assert events[1].published_at is not None and events[1].published_at.astimezone(IST).month == 7
    assert events[1].starts_at is not None and events[1].starts_at.astimezone(IST).month == 10
    assert events[1].starts_at.astimezone(IST).day == 5
    assert events[1].ends_at is not None and events[1].ends_at.astimezone(IST).day == 6

    # Event 3: no event date in title -> starts_at MUST remain None (never replaced by published_at)
    assert events[2].published_at is not None and events[2].published_at.astimezone(IST).year == 2026
    assert events[2].starts_at is None


def test_parse_coimbatore_nic_announcements_html_fixture():
    from app.services.event_discovery.extractors import parse_coimbatore_nic_announcements_html

    html = """
    <html><body>
      <table>
        <thead><tr><th>Title</th><th>Description</th><th>Start Date</th><th>End Date</th><th>File</th></tr></thead>
        <tbody>
          <tr>
            <td>Free Blood Donation Camp at Town Hall</td>
            <td>District blood donation drive organized with CMCH.</td>
            <td>15/01/2027</td>
            <td>15/01/2027</td>
            <td><a href="/uploads/blood-camp-2027.pdf">View Notice</a></td>
          </tr>
        </tbody>
      </table>
    </body></html>
    """
    events = parse_coimbatore_nic_announcements_html(
        html, base_url="https://coimbatore.nic.in/notice_category/announcements/"
    )
    assert len(events) == 1
    ev = events[0]
    assert ev.city == "Coimbatore"
    assert ev.state == "Tamil Nadu"
    assert ev.starts_at is not None
    assert classify_event(ev.title, ev.description) == "medical_camp"
