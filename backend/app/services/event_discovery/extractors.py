"""Modular public healthcare event extractors.

Supports RSS, Atom, JSON API, iCalendar/ICS, Sitemaps, schema.org JSON-LD,
permitted HTML (with source-specific ICMR adapter), and PDF flyer text.
Uses Asia/Kolkata as default Indian timezone and never fabricates missing dates.
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, time, timezone
from typing import Any
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from dateutil import parser as date_parser

from app.services.event_discovery.security import safe_external_url, sanitize_html_text

IST = ZoneInfo("Asia/Kolkata")

_URL_RE = re.compile(r"https?://[^\s<>\"')]+", re.IGNORECASE)
_MONTH_NAMES = (
    r"January|February|March|April|May|June|July|August|September|October|November|December|"
    r"Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec"
)
_DATE_RANGE_RE = re.compile(
    rf"\b({_MONTH_NAMES})\.?\s+"
    r"(\d{1,2})(?:st|nd|rd|th)?\s*(?:[-–]|to|and)\s*(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b",
    re.IGNORECASE,
)
_DMY_RANGE_RE = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s*(?:[-–]|to|and)\s*(\d{1,2})(?:st|nd|rd|th)?\s+"
    rf"({_MONTH_NAMES})\.?,?\s+(\d{{4}})\b",
    re.IGNORECASE,
)
_DMY_SINGLE_RE = re.compile(
    rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH_NAMES})\.?,?\s+(\d{{4}})\b",
    re.IGNORECASE,
)


@dataclass
class DiscoveredEvent:
    title: str
    description: str
    organizer: str
    source_url: str
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    published_at: datetime | None = None
    venue: str | None = None
    location: str | None = None
    city: str | None = None
    state: str | None = None
    country: str = "India"
    delivery_mode: str | None = None
    cost_status: str | None = None
    cost_label: str | None = None
    official_event_url: str | None = None
    registration_url: str | None = None
    poster_url: str | None = None
    external_id: str | None = None
    topics: list[str] = field(default_factory=list)
    cancelled: bool = False


def parse_indian_datetime(
    raw: str | None,
    *,
    default_time: time = time(9, 0),
    dayfirst: bool = False,
) -> datetime | None:
    """Parse a date/datetime string into timezone-aware UTC, defaulting naive dates to IST."""
    if not raw or not str(raw).strip():
        return None
    text = str(raw).strip()
    try:
        dt = date_parser.parse(text, fuzzy=True, dayfirst=dayfirst)
    except (ValueError, OverflowError, TypeError):
        return None
    if dt.tzinfo is None:
        if dt.hour == 0 and dt.minute == 0 and dt.second == 0 and ":" not in text:
            dt = dt.replace(
                hour=default_time.hour,
                minute=default_time.minute,
                second=0,
            )
        dt = dt.replace(tzinfo=IST)
    return dt.astimezone(timezone.utc)


def _extract_date_range_from_text(text: str) -> tuple[datetime | None, datetime | None]:
    """Extract event date ranges/dates like 'February 3-5, 2027' or '5 - 6 October 2024' in IST."""
    src = text or ""
    m = _DATE_RANGE_RE.search(src)
    if m:
        month, d_start, d_end, year = m.groups()
        start = parse_indian_datetime(f"{month} {d_start}, {year}", default_time=time(9, 0))
        end = parse_indian_datetime(f"{month} {d_end}, {year}", default_time=time(17, 0))
        return start, end
    m2 = _DMY_RANGE_RE.search(src)
    if m2:
        d_start, d_end, month, year = m2.groups()
        start = parse_indian_datetime(f"{d_start} {month} {year}", default_time=time(9, 0))
        end = parse_indian_datetime(f"{d_end} {month} {year}", default_time=time(17, 0))
        return start, end
    m3 = _DMY_SINGLE_RE.search(src)
    if m3:
        day, month, year = m3.groups()
        dt = parse_indian_datetime(f"{day} {month} {year}", default_time=time(9, 0))
        return dt, dt
    return None, None


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def parse_rss_feed(xml_text: str, *, organizer: str, base_url: str) -> list[DiscoveredEvent]:
    """Extract event candidates from an RSS 2.0 XML feed."""
    events: list[DiscoveredEvent] = []
    root = ET.fromstring(xml_text)
    for item in root.iter():
        if _local_tag(item.tag).lower() != "item":
            continue
        fields: dict[str, str] = {}
        for child in item:
            fields[_local_tag(child.tag).lower()] = (child.text or "").strip()
        title = sanitize_html_text(fields.get("title"), max_length=255)
        link = safe_external_url(urljoin(base_url, fields["link"])) if fields.get("link") else None
        if not title or not link:
            continue
        desc = sanitize_html_text(fields.get("description") or fields.get("summary"))
        pub_at = parse_indian_datetime(fields.get("pubdate"))
        starts_at, ends_at = _extract_date_range_from_text(f"{title} {desc}")
        events.append(
            DiscoveredEvent(
                title=title,
                description=desc or title,
                organizer=organizer,
                source_url=link,
                official_event_url=link,
                starts_at=starts_at,
                ends_at=ends_at,
                published_at=pub_at,
                external_id=fields.get("guid") or None,
            )
        )
    return events


def parse_atom_feed(xml_text: str, *, organizer: str, base_url: str) -> list[DiscoveredEvent]:
    """Extract event candidates from an Atom XML feed."""
    events: list[DiscoveredEvent] = []
    root = ET.fromstring(xml_text)
    for entry in root.iter():
        if _local_tag(entry.tag).lower() != "entry":
            continue
        title = ""
        desc = ""
        link: str | None = None
        entry_id: str | None = None
        published: datetime | None = None
        for child in entry:
            tag = _local_tag(child.tag).lower()
            if tag == "title":
                title = sanitize_html_text(child.text, max_length=255)
            elif tag in ("summary", "content"):
                if not desc:
                    desc = sanitize_html_text(child.text)
            elif tag == "id":
                entry_id = (child.text or "").strip() or None
            elif tag in ("published", "updated"):
                if published is None:
                    published = parse_indian_datetime(child.text)
            elif tag == "link":
                href = child.attrib.get("href")
                rel = child.attrib.get("rel", "alternate")
                if href and rel in ("alternate", ""):
                    link = safe_external_url(urljoin(base_url, href))
        if not title or not link:
            continue
        starts_at, ends_at = _extract_date_range_from_text(f"{title} {desc}")
        events.append(
            DiscoveredEvent(
                title=title,
                description=desc or title,
                organizer=organizer,
                source_url=link,
                official_event_url=link,
                starts_at=starts_at,
                ends_at=ends_at,
                published_at=published,
                external_id=entry_id,
            )
        )
    return events


def parse_json_feed(
    payload: str | dict | list,
    *,
    organizer: str,
    base_url: str,
) -> list[DiscoveredEvent]:
    """Extract events from a public JSON API response."""
    data = json.loads(payload) if isinstance(payload, str) else payload
    if isinstance(data, dict):
        items = data.get("events") or data.get("items") or data.get("data") or data.get("results") or []
    elif isinstance(data, list):
        items = data
    else:
        return []

    events: list[DiscoveredEvent] = []
    for raw in items:
        if not isinstance(raw, dict):
            continue
        title = sanitize_html_text(raw.get("title") or raw.get("name"), max_length=255)
        if not title:
            continue
        raw_url = raw.get("officialUrl") or raw.get("url") or raw.get("link") or base_url
        source_url = safe_external_url(urljoin(base_url, str(raw_url))) or safe_external_url(base_url)
        if not source_url:
            continue
        reg_url = safe_external_url(raw.get("registrationUrl") or raw.get("registration_url"))
        starts_at = parse_indian_datetime(
            raw.get("startDate") or raw.get("start_date") or raw.get("startsAt")
        )
        ends_at = parse_indian_datetime(
            raw.get("endDate") or raw.get("end_date") or raw.get("endsAt"),
            default_time=time(17, 0),
        )
        desc = sanitize_html_text(raw.get("description") or raw.get("summary") or title)
        events.append(
            DiscoveredEvent(
                title=title,
                description=desc,
                organizer=sanitize_html_text(raw.get("organizer") or organizer, max_length=255) or organizer,
                source_url=source_url,
                official_event_url=source_url,
                registration_url=reg_url,
                starts_at=starts_at,
                ends_at=ends_at,
                venue=sanitize_html_text(raw.get("venue"), max_length=255) or None,
                location=sanitize_html_text(raw.get("location"), max_length=255) or None,
                city=sanitize_html_text(raw.get("city"), max_length=100) or None,
                state=sanitize_html_text(raw.get("state"), max_length=100) or None,
                poster_url=safe_external_url(raw.get("image") or raw.get("posterUrl")),
                external_id=str(raw.get("id")) if raw.get("id") is not None else None,
            )
        )
    return events


def parse_ics_feed(ics_text: str, *, organizer: str, base_url: str) -> list[DiscoveredEvent]:
    """Extract VEVENT entries from an iCalendar (.ics) feed."""
    # Unfold folded lines per RFC 5545
    unfolded = re.sub(r"\r?\n[ \t]", "", ics_text or "")
    events: list[DiscoveredEvent] = []
    in_event = False
    fields: dict[str, str] = {}

    for line in unfolded.splitlines():
        stripped = line.strip()
        if stripped == "BEGIN:VEVENT":
            in_event = True
            fields = {}
            continue
        if stripped == "END:VEVENT" and in_event:
            in_event = False
            title = sanitize_html_text(fields.get("SUMMARY"), max_length=255)
            if not title:
                continue
            url = safe_external_url(fields.get("URL")) or safe_external_url(base_url)
            if not url:
                continue
            desc = sanitize_html_text(fields.get("DESCRIPTION", "").replace("\\n", "\n"))
            loc = sanitize_html_text(fields.get("LOCATION"), max_length=255) or None
            starts_at = parse_indian_datetime(fields.get("DTSTART"))
            ends_at = parse_indian_datetime(fields.get("DTEND"), default_time=time(17, 0))
            cancelled = fields.get("STATUS", "").upper() == "CANCELLED"
            events.append(
                DiscoveredEvent(
                    title=title,
                    description=desc or title,
                    organizer=organizer,
                    source_url=url,
                    official_event_url=url,
                    starts_at=starts_at,
                    ends_at=ends_at,
                    location=loc,
                    venue=loc,
                    external_id=fields.get("UID") or None,
                    cancelled=cancelled,
                )
            )
            continue
        if in_event and ":" in stripped:
            key_part, value = stripped.split(":", 1)
            key = key_part.split(";", 1)[0].upper()
            fields[key] = value.strip()

    return events


def parse_sitemap_xml(xml_text: str) -> list[str]:
    """Extract event-like URLs from a public XML sitemap."""
    urls: list[str] = []
    root = ET.fromstring(xml_text)
    for elem in root.iter():
        if _local_tag(elem.tag).lower() == "loc" and elem.text:
            safe = safe_external_url(elem.text.strip())
            if safe:
                urls.append(safe)
    return urls


def parse_schema_org_events(html_text: str, *, organizer: str, base_url: str) -> list[DiscoveredEvent]:
    """Extract schema.org Event objects from JSON-LD script tags."""
    soup = BeautifulSoup(html_text or "", "html.parser")
    events: list[DiscoveredEvent] = []

    def _handle_obj(obj: Any) -> None:
        if isinstance(obj, list):
            for item in obj:
                _handle_obj(item)
            return
        if not isinstance(obj, dict):
            return
        if "@graph" in obj:
            _handle_obj(obj["@graph"])
        obj_type = obj.get("@type")
        is_event = (
            obj_type == "Event"
            or (isinstance(obj_type, list) and "Event" in obj_type)
        )
        if not is_event:
            return
        title = sanitize_html_text(obj.get("name"), max_length=255)
        if not title:
            return
        url = safe_external_url(urljoin(base_url, str(obj.get("url") or base_url)))
        if not url:
            return
        loc_obj = obj.get("location")
        venue: str | None = None
        location: str | None = None
        if isinstance(loc_obj, dict):
            venue = sanitize_html_text(loc_obj.get("name"), max_length=255) or None
            addr = loc_obj.get("address")
            if isinstance(addr, dict):
                parts = [
                    str(addr.get(k) or "").strip()
                    for k in ("streetAddress", "addressLocality", "addressRegion", "addressCountry")
                ]
                location = ", ".join(p for p in parts if p) or venue
            elif isinstance(addr, str):
                location = sanitize_html_text(addr, max_length=255) or venue
        elif isinstance(loc_obj, str):
            location = sanitize_html_text(loc_obj, max_length=255) or None

        org_obj = obj.get("organizer")
        org_name = organizer
        if isinstance(org_obj, dict) and org_obj.get("name"):
            org_name = sanitize_html_text(org_obj["name"], max_length=255) or organizer
        elif isinstance(org_obj, str):
            org_name = sanitize_html_text(org_obj, max_length=255) or organizer

        offers = obj.get("offers")
        reg_url: str | None = None
        if isinstance(offers, dict):
            reg_url = safe_external_url(offers.get("url"))

        events.append(
            DiscoveredEvent(
                title=title,
                description=sanitize_html_text(obj.get("description") or title),
                organizer=org_name,
                source_url=url,
                official_event_url=url,
                registration_url=reg_url,
                starts_at=parse_indian_datetime(obj.get("startDate")),
                ends_at=parse_indian_datetime(obj.get("endDate"), default_time=time(17, 0)),
                venue=venue,
                location=location,
                poster_url=safe_external_url(
                    obj.get("image")[0]
                    if isinstance(obj.get("image"), list) and obj.get("image")
                    else obj.get("image")
                ),
                cancelled="cancelled" in str(obj.get("eventStatus", "")).lower(),
            )
        )

    for script in soup.find_all("script", type="application/ld+json"):
        if not script.string:
            continue
        try:
            parsed = json.loads(script.string)
        except ValueError:
            continue
        _handle_obj(parsed)

    return events


def parse_icmr_events_html(html_text: str, *, base_url: str) -> list[DiscoveredEvent]:
    """Source-specific adapter for ICMR Workshops/Conferences/Seminars table."""
    soup = BeautifulSoup(html_text or "", "html.parser")
    events: list[DiscoveredEvent] = []
    organizer = "Indian Council of Medical Research (ICMR)"

    for table in soup.find_all("table"):
        for tr in table.find_all("tr"):
            cells = tr.find_all("td")
            if len(cells) < 4:
                continue
            title_raw = cells[1].get_text(" ", strip=True)
            title = sanitize_html_text(title_raw, max_length=255)
            if not title:
                continue

            start_raw = cells[2].get_text(" ", strip=True)
            end_raw = cells[3].get_text(" ", strip=True)
            starts_at = parse_indian_datetime(start_raw, default_time=time(9, 0))
            ends_at = parse_indian_datetime(end_raw, default_time=time(17, 0))

            # Fall back to date range embedded in title (e.g. "February 3-5, 2027")
            if starts_at is None:
                rng_start, rng_end = _extract_date_range_from_text(title_raw)
                starts_at = rng_start
                ends_at = rng_end

            # Extract any embedded official/registration URL inside title text
            embedded_urls = [safe_external_url(u) for u in _URL_RE.findall(title_raw)]
            embedded_urls = [u for u in embedded_urls if u]

            # Extract PDF flyer / details link from last column
            detail_links = []
            if len(cells) >= 5:
                for a in cells[4].find_all("a", href=True):
                    safe = safe_external_url(urljoin(base_url, a["href"]))
                    if safe:
                        detail_links.append(safe)

            official_url = embedded_urls[0] if embedded_urls else (detail_links[0] if detail_links else base_url)
            source_url = detail_links[0] if detail_links else official_url
            reg_url = embedded_urls[0] if embedded_urls else None

            # Keep title readable by stripping trailing URLs if present
            clean_title = _URL_RE.sub("", title).strip(" :-")
            clean_title = re.sub(r"\(\s*Link to join:\s*\)", "", clean_title, flags=re.IGNORECASE).strip()

            events.append(
                DiscoveredEvent(
                    title=(clean_title or title)[:255],
                    description=title,
                    organizer=organizer,
                    source_url=source_url,
                    official_event_url=official_url,
                    registration_url=reg_url,
                    starts_at=starts_at,
                    ends_at=ends_at,
                    country="India",
                )
            )
    return events


def parse_aiims_rishikesh_events_html(html_text: str, *, base_url: str) -> list[DiscoveredEvent]:
    """Source-specific adapter for AIIMS Rishikesh Latest Events page."""
    soup = BeautifulSoup(html_text or "", "html.parser")
    events: list[DiscoveredEvent] = []
    organizer = "AIIMS Rishikesh"
    prefix_date_re = re.compile(
        r"^(\d{1,2}),?\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+(\d{4})\s+(.*)$",
        re.IGNORECASE,
    )
    seen: set[str] = set()

    for a in soup.find_all("a", href=True):
        raw_parent = " ".join(a.parent.get_text(" ", strip=True).split())
        match = prefix_date_re.match(raw_parent)
        if not match:
            continue
        day, mon, year, title_rest = match.groups()
        title = sanitize_html_text(title_rest, max_length=255)
        if not title or title.lower() in seen:
            continue
        seen.add(title.lower())

        # Leading date on AIIMS Rishikesh page is the announcement/publication date.
        published_at = parse_indian_datetime(f"{day} {mon} {year}", default_time=time(9, 0))
        starts_at, ends_at = _extract_date_range_from_text(title)
        if starts_at is not None and ends_at is None:
            ends_at = starts_at

        href = safe_external_url(urljoin(base_url, a["href"])) or base_url
        events.append(
            DiscoveredEvent(
                title=title,
                description=title,
                organizer=organizer,
                source_url=href,
                official_event_url=href,
                starts_at=starts_at,
                ends_at=ends_at,
                published_at=published_at,
                city="Rishikesh",
                state="Uttarakhand",
                country="India",
            )
        )
    return events


def parse_aiims_raipur_workshops_html(html_text: str, *, base_url: str) -> list[DiscoveredEvent]:
    """Source-specific adapter for AIIMS Raipur Workshops & Events HTML table."""
    soup = BeautifulSoup(html_text or "", "html.parser")
    events: list[DiscoveredEvent] = []
    organizer = "AIIMS Raipur"

    for table in soup.find_all("table"):
        for tr in table.find_all("tr"):
            cells = tr.find_all("td")
            if len(cells) < 4:
                continue
            title = sanitize_html_text(cells[1].get_text(" ", strip=True), max_length=255)
            if not title:
                continue
            date_raw = cells[3].get_text(" ", strip=True)
            starts_at = parse_indian_datetime(date_raw, default_time=time(9, 0))
            if starts_at is None:
                starts_at, ends_at = _extract_date_range_from_text(title)
            else:
                ends_at = starts_at

            file_link = None
            a_tag = cells[2].find("a", href=True)
            if a_tag:
                file_link = safe_external_url(urljoin(base_url, a_tag["href"]))
            source_url = file_link or base_url

            events.append(
                DiscoveredEvent(
                    title=title,
                    description=title,
                    organizer=organizer,
                    source_url=source_url,
                    official_event_url=source_url,
                    starts_at=starts_at,
                    ends_at=ends_at,
                    city="Raipur",
                    state="Chhattisgarh",
                    country="India",
                )
            )
    return events


def parse_aiims_mangalagiri_events_html(html_text: str, *, base_url: str) -> list[DiscoveredEvent]:
    """Source-specific adapter for AIIMS Mangalagiri Upcoming Events tables."""
    soup = BeautifulSoup(html_text or "", "html.parser")
    events: list[DiscoveredEvent] = []
    organizer = "AIIMS Mangalagiri"

    for table in soup.find_all("table"):
        for tr in table.find_all("tr"):
            cells = tr.find_all("td")
            if len(cells) < 4:
                continue
            title = sanitize_html_text(cells[1].get_text(" ", strip=True), max_length=255)
            if not title:
                continue
            starts_at = parse_indian_datetime(cells[2].get_text(" ", strip=True), default_time=time(9, 0), dayfirst=True)
            ends_at = parse_indian_datetime(cells[3].get_text(" ", strip=True), default_time=time(17, 0), dayfirst=True)
            file_link = None
            if len(cells) >= 5:
                a_tag = cells[4].find("a", href=True)
                if a_tag:
                    file_link = safe_external_url(urljoin(base_url, a_tag["href"]))
            source_url = file_link or base_url
            events.append(
                DiscoveredEvent(
                    title=title,
                    description=title,
                    organizer=organizer,
                    source_url=source_url,
                    official_event_url=source_url,
                    starts_at=starts_at,
                    ends_at=ends_at,
                    city="Mangalagiri",
                    state="Andhra Pradesh",
                    country="India",
                )
            )
    return events


def parse_coimbatore_nic_announcements_html(html_text: str, *, base_url: str) -> list[DiscoveredEvent]:
    """Source-specific adapter for Coimbatore District official announcements table."""
    soup = BeautifulSoup(html_text or "", "html.parser")
    events: list[DiscoveredEvent] = []
    organizer = "Coimbatore District Administration, Govt. of Tamil Nadu"

    for table in soup.find_all("table"):
        for tr in table.find_all("tr"):
            cells = tr.find_all("td")
            if len(cells) < 4:
                continue
            title = sanitize_html_text(cells[0].get_text(" ", strip=True), max_length=255)
            desc = sanitize_html_text(cells[1].get_text(" ", strip=True), max_length=2000)
            if not title:
                continue
            starts_at = parse_indian_datetime(cells[2].get_text(" ", strip=True), default_time=time(9, 0), dayfirst=True)
            ends_at = parse_indian_datetime(cells[3].get_text(" ", strip=True), default_time=time(17, 0), dayfirst=True)
            if starts_at is None:
                starts_at, ends_at = _extract_date_range_from_text(f"{title} {desc}")
            elif ends_at is None:
                ends_at = starts_at

            file_link = None
            if len(cells) >= 5:
                a_tag = cells[4].find("a", href=True)
                if a_tag:
                    file_link = safe_external_url(urljoin(base_url, a_tag["href"]))
            if not file_link:
                a_title = cells[0].find("a", href=True)
                if a_title:
                    file_link = safe_external_url(urljoin(base_url, a_title["href"]))
            source_url = file_link or base_url
            events.append(
                DiscoveredEvent(
                    title=title,
                    description=desc or title,
                    organizer=organizer,
                    source_url=source_url,
                    official_event_url=source_url,
                    starts_at=starts_at,
                    ends_at=ends_at,
                    city="Coimbatore",
                    state="Tamil Nadu",
                    country="India",
                )
            )
    return events


def parse_cmc_vellore_events_html(html_text: str, *, base_url: str) -> list[DiscoveredEvent]:
    """Source-specific adapter for Christian Medical College (CMC) Vellore Events cards."""
    soup = BeautifulSoup(html_text or "", "html.parser")
    events: list[DiscoveredEvent] = []
    organizer = "Christian Medical College (CMC) Vellore"

    for card in soup.find_all("div", class_="inner-list"):
        heading = card.find(["h2", "h3", "h4"])
        if not heading:
            continue
        title = sanitize_html_text(heading.get_text(" ", strip=True), max_length=255)
        if not title:
            continue

        date_el = card.find("b") or card.find("span")
        date_text = sanitize_html_text(date_el.get_text(" ", strip=True), max_length=120) if date_el else ""
        starts_at, ends_at = _extract_date_range_from_text(date_text or title)
        if starts_at is None:
            starts_at = parse_indian_datetime(date_text, default_time=time(9, 0), dayfirst=True)
            ends_at = starts_at
        if starts_at is None:
            continue

        link_el = card.find("a", href=True)
        raw_href = urljoin(base_url, link_el["href"]) if link_el else base_url
        source_url = safe_external_url(raw_href) or base_url

        img_el = card.find("img", src=True)
        poster_url = safe_external_url(urljoin(base_url, img_el["src"])) if img_el else None

        events.append(
            DiscoveredEvent(
                title=title,
                description=title,
                organizer=organizer,
                source_url=source_url,
                official_event_url=source_url,
                poster_url=poster_url,
                starts_at=starts_at,
                ends_at=ends_at or starts_at,
                city="Vellore",
                state="Tamil Nadu",
                country="India",
            )
        )
    return events


def extract_pdf_flyer_text(pdf_bytes: bytes, max_chars: int = 8000) -> str:
    """Extract text from a permitted public PDF event flyer using PyMuPDF."""
    import fitz

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        text = "\n".join(page.get_text("text") for page in doc)
    finally:
        doc.close()
    return re.sub(r"\s+", " ", text).strip()[:max_chars]
