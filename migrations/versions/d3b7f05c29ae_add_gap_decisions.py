"""add gap decisions

Revision ID: d3b7f05c29ae
Revises: c9f2a7d41e83
Create Date: 2026-12-24 17:00:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'd3b7f05c29ae'
down_revision = 'c9f2a7d41e83'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'gap_decisions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('community_id', sa.Integer(), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('category', sa.String(length=20), nullable=False),
        sa.Column('time_window', sa.String(length=20), nullable=True),
        sa.Column('week_part', sa.String(length=20), nullable=False),
        sa.Column('max_price_cents', sa.Integer(), nullable=True),
        sa.Column('needs', postgresql.ARRAY(sa.String(length=20)), nullable=False),
        sa.Column('decision', sa.String(length=20), nullable=False),
        sa.Column('formula_version', sa.SmallInteger(), nullable=False),
        sa.Column('made_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('cover', sa.String(length=20), nullable=False),
        sa.Column('covered_weekdays', postgresql.ARRAY(sa.SmallInteger()), nullable=False),
        sa.Column('unknown_weekdays', postgresql.ARRAY(sa.SmallInteger()), nullable=False),
        sa.Column('offers', sa.Integer(), nullable=False),
        sa.Column('known_offers', sa.Integer(), nullable=False),
        sa.Column('checked_offers', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('asked_at_least', sa.Integer(), nullable=False),
        sa.Column('wrote_at_least', sa.Integer(), nullable=False),
        sa.Column('searched_at_least', sa.Integer(), nullable=False),
        sa.Column('found_at_least', sa.Integer(), nullable=False),
        sa.Column('not_found_at_least', sa.Integer(), nullable=False),
        sa.CheckConstraint("category IN ('meals', 'coffee', 'groceries', 'shopping', 'personal_care', 'repairs', 'study_space', 'sports', 'entertainment', 'transport', 'other')", name='ck_gap_decisions_category'),
        sa.CheckConstraint("cover IN ('full', 'some_days', 'far_away', 'none', 'unknown')", name='ck_gap_decisions_cover'),
        sa.CheckConstraint("decision <> 'likely_gap' OR (cover = 'none' AND asked_at_least > 0)", name='ck_gap_decisions_gap'),
        sa.CheckConstraint("decision IN ('matched', 'likely_gap', 'said_no', 'supply_unknown', 'unclear')", name='ck_gap_decisions_decision'),
        sa.CheckConstraint("time_window IN ('morning', 'afternoon', 'evening', 'late_night')", name='ck_gap_decisions_time_window'),
        sa.CheckConstraint("week_part IN ('weekdays', 'weekend')", name='ck_gap_decisions_week_part'),
        sa.CheckConstraint('asked_at_least > 0 OR wrote_at_least > 0', name='ck_gap_decisions_people'),
        sa.CheckConstraint('max_price_cents IN (1000, 2000, 3500, 5000, 10000)', name='ck_gap_decisions_price'),
        sa.ForeignKeyConstraint(['community_id'], ['communities.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(
        'uq_gap_decisions_need',
        'gap_decisions',
        ['community_id', 'day', 'category', 'time_window', 'week_part', 'max_price_cents', 'needs'],
        unique=True,
        postgresql_nulls_not_distinct=True,
    )


def downgrade():
    op.drop_table('gap_decisions')
