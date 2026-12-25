"""Modular India-wide public healthcare event discovery package."""

from app.services.event_discovery.classifier import (
    classify_event,
    extract_indian_location,
    location_priority_rank,
)
from app.services.event_discovery.collector import (
    collect_all_enabled_sources,
    collect_source_events,
    seed_default_sources,
)
from app.services.event_discovery.registry import DEFAULT_EVENT_SOURCES

__all__ = [
    "DEFAULT_EVENT_SOURCES",
    "classify_event",
    "collect_all_enabled_sources",
    "collect_source_events",
    "extract_indian_location",
    "location_priority_rank",
    "seed_default_sources",
]
