"""add event discovery tables and columns

Revision ID: f1a2b3c4d5e6
Revises: d1e2f3a4b5c6
Create Date: 2026-12-24 22:15:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f1a2b3c4d5e6"
down_revision: Union[str, Sequence[str], None] = "d1e2f3a4b5c6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())
    existing_cp_cols = {c["name"] for c in inspector.get_columns("community_programs")}
    existing_cp_indexes = {i["name"] for i in inspector.get_indexes("community_programs")}

    # Additive columns on existing community_programs table
    columns_to_add = [
        sa.Column("city", sa.String(100), nullable=True),
        sa.Column("state", sa.String(100), nullable=True),
        sa.Column("country", sa.String(100), nullable=True, server_default="India"),
        sa.Column("venue", sa.String(255), nullable=True),
        sa.Column("timezone_name", sa.String(64), nullable=True, server_default="Asia/Kolkata"),
        sa.Column("delivery_mode", sa.String(20), nullable=True, server_default="offline"),
        sa.Column("cost_status", sa.String(20), nullable=True, server_default="unspecified"),
        sa.Column("cost_label", sa.String(100), nullable=True),
        sa.Column("official_event_url", sa.String(500), nullable=True),
        sa.Column("source_url", sa.String(500), nullable=True),
        sa.Column("source_name", sa.String(255), nullable=True),
        sa.Column("canonical_url", sa.String(500), nullable=True),
        sa.Column("poster_url", sa.String(500), nullable=True),
        sa.Column("trust_level", sa.String(30), nullable=True, server_default="public_organization"),
        sa.Column("dedupe_key", sa.String(64), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_discovered", sa.Boolean(), nullable=True, server_default=sa.false()),
    ]
    for col in columns_to_add:
        if col.name not in existing_cp_cols:
            op.add_column("community_programs", col)

    for idx_name, idx_cols in (
        ("ix_community_programs_city", ["city"]),
        ("ix_community_programs_state", ["state"]),
        ("ix_community_programs_canonical_url", ["canonical_url"]),
        ("ix_community_programs_dedupe_key", ["dedupe_key"]),
    ):
        if idx_name not in existing_cp_indexes:
            op.create_index(idx_name, "community_programs", idx_cols)

    if "event_sources" not in existing_tables:
        op.create_table(
            "event_sources",
            sa.Column("id", sa.UUID(), primary_key=True),
            sa.Column("name", sa.String(255), nullable=False, unique=True),
            sa.Column("base_url", sa.String(500), nullable=False),
            sa.Column("source_category", sa.String(100), nullable=False),
            sa.Column("geographic_coverage", sa.String(100), nullable=False, server_default="All India"),
            sa.Column("source_type", sa.String(50), nullable=False),
            sa.Column("collection_method", sa.String(50), nullable=False),
            sa.Column("allowed_domains", sa.JSON(), nullable=False),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("trust_level", sa.String(30), nullable=False, server_default="public_organization"),
            sa.Column("robots_status", sa.String(50), nullable=False, server_default="unchecked"),
            sa.Column("usage_restrictions", sa.Text(), nullable=True),
            sa.Column("etag", sa.String(255), nullable=True),
            sa.Column("last_modified", sa.String(255), nullable=True),
            sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_successful_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_error", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_event_sources_enabled", "event_sources", ["enabled"])

    if "event_source_links" not in existing_tables:
        op.create_table(
            "event_source_links",
            sa.Column("id", sa.UUID(), primary_key=True),
            sa.Column("program_id", sa.UUID(), sa.ForeignKey("community_programs.id", ondelete="CASCADE"), nullable=False),
            sa.Column("source_id", sa.UUID(), sa.ForeignKey("event_sources.id", ondelete="CASCADE"), nullable=False),
            sa.Column("source_url", sa.String(500), nullable=False),
            sa.Column("external_id", sa.String(255), nullable=True),
            sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("program_id", "source_url", name="uq_event_source_link_program_url"),
        )
        op.create_index("ix_event_source_links_program_id", "event_source_links", ["program_id"])
        op.create_index("ix_event_source_links_source_id", "event_source_links", ["source_id"])

    if "event_collection_runs" not in existing_tables:
        op.create_table(
            "event_collection_runs",
            sa.Column("id", sa.UUID(), primary_key=True),
            sa.Column("source_id", sa.UUID(), sa.ForeignKey("event_sources.id", ondelete="CASCADE"), nullable=False),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("status", sa.String(30), nullable=False),
            sa.Column("events_found", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("events_created", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("events_updated", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("events_skipped", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_event_collection_runs_source_id", "event_collection_runs", ["source_id"])


def downgrade() -> None:
    op.drop_table("event_collection_runs")
    op.drop_table("event_source_links")
    op.drop_table("event_sources")

    for idx in (
        "ix_community_programs_dedupe_key",
        "ix_community_programs_canonical_url",
        "ix_community_programs_state",
        "ix_community_programs_city",
    ):
        op.drop_index(idx, table_name="community_programs")

    for col in (
        "is_discovered",
        "last_verified_at",
        "published_at",
        "dedupe_key",
        "trust_level",
        "poster_url",
        "canonical_url",
        "source_name",
        "source_url",
        "official_event_url",
        "cost_label",
        "cost_status",
        "delivery_mode",
        "timezone_name",
        "venue",
        "country",
        "state",
        "city",
    ):
        op.drop_column("community_programs", col)
