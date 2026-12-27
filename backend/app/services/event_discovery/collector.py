"""Safe, rate-limited, idempotent public healthcare event collector."""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone

import httpx
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import (
    CommunityProgram,
    EventCollectionRun,
    EventSource,
    EventSourceLink,
)
from app.services.event_discovery.classifier import (
    classify_event,
    compute_dedupe_key,
    compute_event_status,
    detect_cost_status,
    detect_delivery_mode,
    extract_indian_location,
)
from app.services.event_discovery.extractors import (
    DiscoveredEvent,
    parse_aiims_mangalagiri_events_html,
    parse_aiims_raipur_workshops_html,
    parse_aiims_rishikesh_events_html,
    parse_atom_feed,
    parse_cmc_vellore_events_html,
    parse_coimbatore_nic_announcements_html,
    parse_icmr_events_html,
    parse_ics_feed,
    parse_json_feed,
    parse_rss_feed,
    parse_schema_org_events,
)
from app.services.event_discovery.registry import DEFAULT_EVENT_SOURCES
from app.services.event_discovery.security import (
    COLLECTOR_USER_AGENT,
    UnsafeUrlError,
    canonicalize_url,
    safe_external_url,
    validate_redirect_url,
    validate_safe_url,
)

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT_SECONDS = 20.0
DEFAULT_MAX_RETRIES = 2
DEFAULT_MAX_REDIRECTS = 3
DEFAULT_RATE_LIMIT_DELAY_SECONDS = 1.0


async def seed_default_sources(db: AsyncSession) -> list[EventSource]:
    """Ensure default public-source registry rows exist without overwriting admin changes."""
    existing_res = await db.execute(select(EventSource))
    existing_by_name = {s.name: s for s in existing_res.scalars().all()}
    created_or_existing: list[EventSource] = []

    for spec in DEFAULT_EVENT_SOURCES:
        if spec["name"] in existing_by_name:
            created_or_existing.append(existing_by_name[spec["name"]])
            continue
        source = EventSource(
            id=uuid.uuid4(),
            name=spec["name"],
            base_url=spec["base_url"],
            source_category=spec["source_category"],
            geographic_coverage=spec["geographic_coverage"],
            source_type=spec["source_type"],
            collection_method=spec["collection_method"],
            allowed_domains=spec["allowed_domains"],
            enabled=spec["enabled"],
            trust_level=spec["trust_level"],
            robots_status=spec["robots_status"],
            usage_restrictions=spec["usage_restrictions"],
        )
        db.add(source)
        created_or_existing.append(source)

    await db.commit()
    return created_or_existing


async def _fetch_with_safety(
    url: str,
    *,
    allowed_domains: list[str],
    etag: str | None = None,
    last_modified: str | None = None,
    client: httpx.AsyncClient | None = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    max_retries: int = DEFAULT_MAX_RETRIES,
) -> tuple[int, str, dict[str, str]]:
    """Fetch a public URL with SSRF, redirect, allowed-domain, timeout, and backoff guards."""
    headers = {"User-Agent": COLLECTOR_USER_AGENT}
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified

    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(timeout=httpx.Timeout(timeout), follow_redirects=False)

    try:
        current_url = validate_safe_url(url, allowed_domains=allowed_domains, resolve_dns=False)
        for attempt in range(max_retries + 1):
            try:
                redirects = 0
                while True:
                    response = await client.get(current_url, headers=headers)
                    if response.status_code in (301, 302, 303, 307, 308):
                        location = response.headers.get("location")
                        if not location:
                            raise UnsafeUrlError("Redirect response missing Location header.")
                        redirects += 1
                        if redirects > DEFAULT_MAX_REDIRECTS:
                            raise UnsafeUrlError("Too many redirects.")
                        current_url = validate_redirect_url(
                            current_url,
                            location,
                            allowed_domains=allowed_domains,
                            resolve_dns=False,
                        )
                        continue
                    break

                if response.status_code == 304:
                    return 304, "", dict(response.headers)
                if response.status_code >= 500 and attempt < max_retries:
                    await asyncio.sleep(0.5 * (2 ** attempt))
                    continue
                response.raise_for_status()
                return response.status_code, response.text, dict(response.headers)
            except (httpx.TimeoutException, httpx.TransportError):
                if attempt < max_retries:
                    await asyncio.sleep(0.5 * (2 ** attempt))
                    continue
                raise
    finally:
        if owns_client:
            await client.aclose()

    raise RuntimeError("Exhausted HTTP retries.")


def extract_events_for_source(source: EventSource, body: str) -> list[DiscoveredEvent]:
    """Dispatch fetched response body to the appropriate extractor."""
    method = (source.collection_method or "").lower()
    url_l = source.base_url.lower()
    if "icmr.gov.in" in url_l:
        events = parse_icmr_events_html(body, base_url=source.base_url)
        if events:
            return events
        return parse_schema_org_events(body, organizer=source.name, base_url=source.base_url)
    if "aiimsrishikesh.edu.in" in url_l:
        return parse_aiims_rishikesh_events_html(body, base_url=source.base_url)
    if "aiimsraipur.edu.in" in url_l:
        return parse_aiims_raipur_workshops_html(body, base_url=source.base_url)
    if "aiimsmangalagiri.edu.in" in url_l:
        return parse_aiims_mangalagiri_events_html(body, base_url=source.base_url)
    if "coimbatore.nic.in" in url_l:
        return parse_coimbatore_nic_announcements_html(body, base_url=source.base_url)
    if "cmch-vellore.edu" in url_l:
        return parse_cmc_vellore_events_html(body, base_url=source.base_url)
    if method == "rss":
        return parse_rss_feed(body, organizer=source.name, base_url=source.base_url)
    if method == "atom":
        return parse_atom_feed(body, organizer=source.name, base_url=source.base_url)
    if method == "json_api":
        return parse_json_feed(body, organizer=source.name, base_url=source.base_url)
    if method == "ics":
        return parse_ics_feed(body, organizer=source.name, base_url=source.base_url)
    if method in ("schema_org", "html"):
        return parse_schema_org_events(body, organizer=source.name, base_url=source.base_url)
    return []


async def _upsert_source_link(
    db: AsyncSession,
    *,
    program: CommunityProgram,
    source: EventSource,
    source_url: str,
    external_id: str | None,
    now: datetime,
) -> None:
    existing_res = await db.execute(
        select(EventSourceLink).where(
            EventSourceLink.program_id == program.id,
            EventSourceLink.source_url == source_url,
        )
    )
    link = existing_res.scalar_one_or_none()
    if link is None:
        db.add(
            EventSourceLink(
                id=uuid.uuid4(),
                program_id=program.id,
                source_id=source.id,
                source_url=source_url,
                external_id=external_id,
                first_seen_at=now,
                last_seen_at=now,
            )
        )
    else:
        link.last_seen_at = now
        if external_id and not link.external_id:
            link.external_id = external_id


async def _merge_or_create_event(
    db: AsyncSession,
    source: EventSource,
    ev: DiscoveredEvent,
    *,
    now: datetime,
) -> str:
    """Persist a discovered event with dedupe + non-destructive merging.

    Returns 'created', 'updated', or 'skipped'.
    """
    program_type = classify_event(ev.title, ev.description)
    if program_type is None:
        return "skipped"

    if ev.starts_at is None:
        # Never invent an upcoming date when source omits it.
        return "skipped"

    ends_at = ev.ends_at or ev.starts_at
    delivery_mode = ev.delivery_mode or detect_delivery_mode(
        ev.title, ev.description, ev.location or ""
    )
    cost_status, cost_label = (
        (ev.cost_status, ev.cost_label or "Fee not specified")
        if ev.cost_status
        else detect_cost_status(ev.title, ev.description)
    )

    city, state, country = (
        (ev.city, ev.state, ev.country or "India")
        if (ev.city or ev.state)
        else extract_indian_location(
            f"{ev.title} {ev.description} {ev.location or ''} {ev.venue or ''}",
            delivery_mode=delivery_mode,
        )
    )
    location_text = ev.location or ev.venue
    if not location_text:
        if city and state:
            location_text = f"{city}, {state}"
        elif state:
            location_text = state
        elif delivery_mode == "online":
            location_text = "Online"
        else:
            location_text = "India (see official source)"

    safe_source_url = safe_external_url(ev.source_url) or safe_external_url(source.base_url)
    if not safe_source_url:
        return "skipped"
    safe_official_url = safe_external_url(ev.official_event_url) or safe_source_url
    safe_reg_url = safe_external_url(ev.registration_url)
    safe_poster_url = safe_external_url(ev.poster_url)
    canon_url = canonicalize_url(safe_official_url) or canonicalize_url(safe_source_url)
    dedupe_key = compute_dedupe_key(
        title=ev.title,
        starts_at=ev.starts_at,
        organizer=ev.organizer,
        location=location_text,
    )
    computed_status = compute_event_status(
        ev.starts_at,
        ends_at,
        now=now,
        cancelled=ev.cancelled,
    )

    # Deduplicate by canonical_url, dedupe_key, or exact (title, starts_at)
    conditions = [CommunityProgram.dedupe_key == dedupe_key]
    if canon_url:
        conditions.append(CommunityProgram.canonical_url == canon_url)
    existing_res = await db.execute(
        select(CommunityProgram).where(or_(*conditions)).limit(1)
    )
    existing = existing_res.scalar_one_or_none()
    if existing is None:
        title_date_res = await db.execute(
            select(CommunityProgram)
            .where(
                CommunityProgram.title == ev.title[:255],
                CommunityProgram.starts_at == ev.starts_at,
            )
            .limit(1)
        )
        existing = title_date_res.scalar_one_or_none()

    if existing is not None:
        # Preserve reliable existing data; fill in only missing fields or newer status.
        changed = False
        for attr, value in (
            ("description", ev.description if len(ev.description) > len(existing.description or "") else None),
            ("city", city if not existing.city else None),
            ("state", state if not existing.state else None),
            ("venue", ev.venue if not existing.venue else None),
            ("registration_url", safe_reg_url if not existing.registration_url else None),
            ("official_event_url", safe_official_url if not existing.official_event_url else None),
            ("poster_url", safe_poster_url if not existing.poster_url else None),
            ("cost_status", cost_status if existing.cost_status == "unspecified" and cost_status != "unspecified" else None),
            ("cost_label", cost_label if existing.cost_status == "unspecified" and cost_status != "unspecified" else None),
            ("published_at", ev.published_at if not existing.published_at else None),
        ):
            if value is not None:
                setattr(existing, attr, value)
                changed = True

        # Upgrade trust level if a more authoritative source confirms the event
        trust_rank = {
            "official_government": 3,
            "institution": 2,
            "public_organization": 1,
            "needs_verification": 0,
        }
        if trust_rank.get(source.trust_level, 0) > trust_rank.get(existing.trust_level or "", 0):
            existing.trust_level = source.trust_level
            changed = True

        if existing.status != "cancelled" and computed_status != existing.status:
            existing.status = computed_status
            changed = True

        existing.last_verified_at = now
        await _upsert_source_link(
            db,
            program=existing,
            source=source,
            source_url=safe_source_url,
            external_id=ev.external_id,
            now=now,
        )
        return "updated" if changed else "skipped"

    program = CommunityProgram(
        id=uuid.uuid4(),
        title=ev.title[:255],
        program_type=program_type,
        organizer=(ev.organizer or source.name)[:255],
        description=ev.description[:4000],
        location=location_text[:255],
        city=city[:100] if city else None,
        state=state[:100] if state else None,
        country=country[:100],
        venue=ev.venue[:255] if ev.venue else None,
        timezone_name="Asia/Kolkata",
        delivery_mode=delivery_mode,
        cost_status=cost_status,
        cost_label=cost_label[:100],
        starts_at=ev.starts_at,
        ends_at=ends_at,
        registration_url=safe_reg_url,
        official_event_url=safe_official_url,
        source_url=safe_source_url,
        source_name=source.name[:255],
        canonical_url=canon_url,
        poster_url=safe_poster_url,
        trust_level=source.trust_level,
        dedupe_key=dedupe_key,
        published_at=ev.published_at,
        last_verified_at=now,
        is_discovered=True,
        status=computed_status,
        topics=ev.topics or [program_type.replace("_", " ")],
    )
    db.add(program)
    await db.flush()
    await _upsert_source_link(
        db,
        program=program,
        source=source,
        source_url=safe_source_url,
        external_id=ev.external_id,
        now=now,
    )
    return "created"


async def collect_source_events(
    db: AsyncSession,
    source: EventSource,
    *,
    client: httpx.AsyncClient | None = None,
    bypass_cache: bool = False,
) -> EventCollectionRun:
    """Run collection for a single EventSource and record run history."""
    now = datetime.now(timezone.utc)
    source_id = source.id
    source_name = source.name
    run = EventCollectionRun(
        id=uuid.uuid4(),
        source_id=source_id,
        started_at=now,
        status="skipped",
    )
    db.add(run)
    await db.flush()

    if not source.enabled:
        run.status = "skipped"
        run.error_message = "Source is disabled."
        run.finished_at = datetime.now(timezone.utc)
        await db.commit()
        return run

    source.last_checked_at = now
    try:
        status_code, body, headers = await _fetch_with_safety(
            source.base_url,
            allowed_domains=list(source.allowed_domains or []),
            etag=None if bypass_cache else source.etag,
            last_modified=None if bypass_cache else source.last_modified,
            client=client,
        )
        if status_code == 304:
            run.status = "not_modified"
            run.finished_at = datetime.now(timezone.utc)
            source.last_successful_at = run.finished_at
            source.last_error = None
            await db.commit()
            return run

        discovered = extract_events_for_source(source, body)
        run.events_found = len(discovered)

        for ev in discovered:
            outcome = await _merge_or_create_event(db, source, ev, now=now)
            if outcome == "created":
                run.events_created += 1
            elif outcome == "updated":
                run.events_updated += 1
            else:
                run.events_skipped += 1

        lower_headers = {k.lower(): v for k, v in headers.items()}
        if lower_headers.get("etag"):
            source.etag = lower_headers["etag"][:255]
        if lower_headers.get("last-modified"):
            source.last_modified = lower_headers["last-modified"][:255]

        source.last_successful_at = datetime.now(timezone.utc)
        source.last_error = None
        run.status = "success"
        run.finished_at = source.last_successful_at
        await db.commit()
        logger.info(
            "Collected source '%s': found=%d created=%d updated=%d skipped=%d",
            source_name,
            run.events_found,
            run.events_created,
            run.events_updated,
            run.events_skipped,
        )
        return run
    except Exception as exc:
        await db.rollback()
        err_msg = f"{type(exc).__name__}: {str(exc)[:300]}"
        src_res = await db.execute(select(EventSource).where(EventSource.id == source_id))
        persisted_source = src_res.scalar_one_or_none()
        if persisted_source is not None:
            persisted_source.last_checked_at = now
            persisted_source.last_error = err_msg
        run = EventCollectionRun(
            id=uuid.uuid4(),
            source_id=source_id,
            started_at=now,
            finished_at=datetime.now(timezone.utc),
            status="failed",
            error_message=err_msg,
        )
        db.add(run)
        await db.commit()
        logger.warning("Event source '%s' collection failed: %s", source_name, err_msg)
        return run


async def collect_all_enabled_sources(
    db: AsyncSession,
    *,
    bypass_cache: bool = False,
) -> list[EventCollectionRun]:
    """Seed defaults and collect from all enabled sources sequentially with conservative pacing."""
    await seed_default_sources(db)
    result = await db.execute(
        select(EventSource).where(EventSource.enabled.is_(True)).order_by(EventSource.name)
    )
    sources = list(result.scalars().all())
    runs: list[EventCollectionRun] = []

    for idx, source in enumerate(sources):
        if idx > 0:
            await asyncio.sleep(DEFAULT_RATE_LIMIT_DELAY_SECONDS)
        run = await collect_source_events(db, source, bypass_cache=bypass_cache)
        runs.append(run)

    return runs
