"""add limited offers

Revision ID: a83d51c7e2f4
Revises: 5c2e7f91d0a6
Create Date: 2026-12-25 01:10:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'a83d51c7e2f4'
down_revision = '5c2e7f91d0a6'
branch_labels = None
depends_on = None

BEFORE = (
    "'offer_added', 'offer_changed', 'offer_deleted', 'hours_changed', "
    "'member_added', 'member_changed', 'member_removed'"
)
NEW = "'limited_offer_added', 'limited_offer_changed', 'limited_offer_step'"


def replace_actions(actions):
    op.drop_constraint('ck_business_changes_action', 'business_changes', type_='check')
    op.create_check_constraint('ck_business_changes_action', 'business_changes', f'action IN ({actions})')


def upgrade():
    replace_actions(f'{BEFORE}, {NEW}')
    op.create_unique_constraint('uq_business_locations_business', 'business_locations', ['id', 'business_id'])
    op.create_table(
        'limited_offers',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('business_id', sa.Integer(), nullable=False),
        sa.Column('is_synthetic', sa.Boolean(), nullable=False),
        sa.Column('location_id', sa.Integer(), nullable=False),
        sa.Column('state', sa.String(length=20), nullable=False),
        sa.Column('version', sa.Integer(), server_default='1', nullable=False),
        sa.Column('need_id', sa.Uuid(), nullable=False),
        sa.Column('category', sa.String(length=30), nullable=False),
        sa.Column('time_window', sa.String(length=20), nullable=True),
        sa.Column('week_part', sa.String(length=20), nullable=False),
        sa.Column('max_price_cents', sa.Integer(), nullable=True),
        sa.Column('needs', postgresql.ARRAY(sa.String(length=30)), nullable=False),
        sa.Column('title', sa.String(length=80), nullable=False),
        sa.Column('details', sa.String(length=600), nullable=False),
        sa.Column('price_cents', sa.Integer(), nullable=True),
        sa.Column('capacity', sa.SmallInteger(), nullable=False),
        sa.Column('interest_goal', sa.SmallInteger(), nullable=True),
        sa.Column('runs_days', sa.SmallInteger(), nullable=False),
        sa.Column('review_note', sa.String(length=300), nullable=True),
        sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('collects_until', sa.DateTime(timezone=True), nullable=True),
        sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('ends_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('capacity BETWEEN 1 AND 1000', name='ck_limited_offers_capacity'),
        sa.CheckConstraint("category IN ('meals', 'coffee', 'groceries', 'shopping', 'personal_care', 'repairs', 'study_space', 'sports', 'entertainment', 'transport', 'other')", name='ck_limited_offers_category'),
        sa.CheckConstraint("state <> 'collecting' OR (interest_goal IS NOT NULL AND collects_until IS NOT NULL)", name='ck_limited_offers_collecting'),
        sa.CheckConstraint('runs_days BETWEEN 1 AND 60', name='ck_limited_offers_days'),
        sa.CheckConstraint('interest_goal BETWEEN CASE WHEN is_synthetic THEN 5 ELSE 11 END AND 1000', name='ck_limited_offers_goal'),
        sa.CheckConstraint('price_cents BETWEEN 0 AND 10000000', name='ck_limited_offers_price'),
        sa.CheckConstraint("(state IN ('published', 'ended')) = (published_at IS NOT NULL) AND (published_at IS NULL) = (ends_at IS NULL)", name='ck_limited_offers_published'),
        sa.CheckConstraint("is_synthetic OR reviewed_at IS NOT NULL OR state IN ('draft', 'in_review', 'cancelled')", name='ck_limited_offers_review'),
        sa.CheckConstraint("state IN ('draft', 'in_review', 'collecting', 'ready', 'published', 'ended', 'cancelled')", name='ck_limited_offers_state'),
        sa.CheckConstraint("title = btrim(title) AND title <> '' AND details = btrim(details) AND details <> ''", name='ck_limited_offers_text'),
        sa.CheckConstraint("time_window IN ('morning', 'afternoon', 'evening', 'late_night')", name='ck_limited_offers_time_window'),
        sa.CheckConstraint("week_part IN ('weekdays', 'weekend')", name='ck_limited_offers_week_part'),
        sa.ForeignKeyConstraint(['business_id', 'is_synthetic'], ['businesses.id', 'businesses.is_synthetic'], name='fk_limited_offers_business', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['location_id', 'business_id'], ['business_locations.id', 'business_locations.business_id'], name='fk_limited_offers_location', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('id', 'business_id', name='uq_limited_offers_business'),
    )
    op.create_index('ix_limited_offers_business', 'limited_offers', ['business_id', 'id'], unique=False)
    op.create_index('ix_limited_offers_state', 'limited_offers', ['state'], unique=False)


def downgrade():
    op.drop_table('limited_offers')
    op.drop_constraint('uq_business_locations_business', 'business_locations', type_='unique')
    # The older rule doesn't allow these rows.
    op.execute(f'DELETE FROM business_changes WHERE action IN ({NEW})')
    replace_actions(BEFORE)
