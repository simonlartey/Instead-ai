"""add demand requests

Revision ID: ac4af1b858c0
Revises: a4d06e2f91b7
Create Date: 2026-12-24 01:26:16.701685

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'ac4af1b858c0'
down_revision = 'a4d06e2f91b7'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'communities',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=80), nullable=False),
        sa.Column('latitude', sa.Double(), nullable=False),
        sa.Column('longitude', sa.Double(), nullable=False),
        sa.Column('radius_km', sa.SmallInteger(), nullable=False),
        sa.Column('time_zone', sa.String(length=64), nullable=False),
        sa.Column('minimum_group_size', sa.SmallInteger(), nullable=False),
        sa.Column('is_synthetic', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint(
            'latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180',
            name='ck_communities_center',
        ),
        sa.CheckConstraint(
            'minimum_group_size >= CASE WHEN is_synthetic THEN 5 ELSE 11 END',
            name='ck_communities_group_size',
        ),
        sa.CheckConstraint('radius_km > 0 AND radius_km <= 100', name='ck_communities_radius'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('id', 'is_synthetic', name='uq_communities_kind'),
        sa.UniqueConstraint('name'),
    )
    op.create_table(
        'consent_records',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('version', sa.SmallInteger(), nullable=False),
        sa.Column('granted_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('withdrawn_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_consent_records_user_id', 'consent_records', ['user_id'])
    op.create_index('uq_consent_records_active', 'consent_records', ['user_id'], unique=True, postgresql_where=sa.text('withdrawn_at IS NULL'))
    op.create_table(
        'consumer_requests',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('community_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('is_shared', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('category', sa.String(length=20), nullable=False),
        sa.Column('budget_cents', sa.Integer(), nullable=True),
        sa.Column('time_window', sa.String(length=20), nullable=True),
        sa.Column('needs', postgresql.ARRAY(sa.String(length=20)), nullable=False),
        sa.CheckConstraint(
            "category IN ('meals', 'coffee', 'groceries', 'shopping', 'personal_care', 'repairs', 'study_space', 'sports', 'entertainment', 'transport', 'other')",
            name='ck_consumer_requests_category',
        ),
        sa.CheckConstraint(
            "needs <@ ARRAY['delivery', 'group_friendly', 'outdoor', 'outlets', 'quiet', 'student_discount', 'vegetarian', 'walkable', 'wifi']::varchar[]",
            name='ck_consumer_requests_needs',
        ),
        sa.CheckConstraint(
            "status IN ('open', 'cancelled', 'ended')",
            name='ck_consumer_requests_status',
        ),
        sa.CheckConstraint(
            "time_window IN ('morning', 'afternoon', 'evening', 'late_night')",
            name='ck_consumer_requests_time_window',
        ),
        sa.CheckConstraint(
            'budget_cents IN (1000, 2000, 3500, 5000, 10000)',
            name='ck_consumer_requests_budget',
        ),
        sa.ForeignKeyConstraint(['community_id'], ['communities.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_consumer_requests_created_at', 'consumer_requests', ['created_at'])
    op.create_index('ix_consumer_requests_user', 'consumer_requests', ['user_id', 'created_at'])
    op.create_index('uq_consumer_requests_open', 'consumer_requests', ['user_id', 'community_id', 'category', 'budget_cents', 'time_window', 'needs'], unique=True, postgresql_where=sa.text("status = 'open'"), postgresql_nulls_not_distinct=True)
    op.create_table(
        'demand_events',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('schema_version', sa.SmallInteger(), nullable=False),
        sa.Column('event_type', sa.String(length=30), nullable=False),
        sa.Column('source', sa.String(length=20), nullable=False),
        sa.Column('community_id', sa.Integer(), nullable=False),
        sa.Column('is_synthetic', sa.Boolean(), nullable=False),
        sa.Column('person_code', sa.String(length=64), nullable=False),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('outcome', sa.String(length=20), nullable=True),
        sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('received_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('category', sa.String(length=20), nullable=False),
        sa.Column('budget_cents', sa.Integer(), nullable=True),
        sa.Column('time_window', sa.String(length=20), nullable=True),
        sa.Column('needs', postgresql.ARRAY(sa.String(length=20)), nullable=False),
        sa.CheckConstraint(
            "(event_type = 'result_feedback') = (outcome IS NOT NULL) AND outcome IN ('found', 'not_found')",
            name='ck_demand_events_outcome',
        ),
        sa.CheckConstraint(
            "category IN ('meals', 'coffee', 'groceries', 'shopping', 'personal_care', 'repairs', 'study_space', 'sports', 'entertainment', 'transport', 'other')",
            name='ck_demand_events_category',
        ),
        sa.CheckConstraint("currency = 'USD'", name='ck_demand_events_currency'),
        sa.CheckConstraint(
            "event_type IN ('need_requested', 'result_feedback')",
            name='ck_demand_events_type',
        ),
        sa.CheckConstraint(
            "needs <@ ARRAY['delivery', 'group_friendly', 'outdoor', 'outlets', 'quiet', 'student_discount', 'vegetarian', 'walkable', 'wifi']::varchar[]",
            name='ck_demand_events_needs',
        ),
        sa.CheckConstraint("source = 'app'", name='ck_demand_events_source'),
        sa.CheckConstraint(
            "time_window IN ('morning', 'afternoon', 'evening', 'late_night')",
            name='ck_demand_events_time_window',
        ),
        sa.CheckConstraint(
            'budget_cents IN (1000, 2000, 3500, 5000, 10000)',
            name='ck_demand_events_budget',
        ),
        sa.ForeignKeyConstraint(['community_id', 'is_synthetic'], ['communities.id', 'communities.is_synthetic'], name='fk_demand_events_community'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_demand_events_community', 'demand_events', ['community_id', 'occurred_at'])
    op.create_index('ix_demand_events_occurred_at', 'demand_events', ['occurred_at'])
    op.create_index('ix_demand_events_person_code', 'demand_events', ['person_code'])
    op.create_table(
        'event_outbox',
        sa.Column('event_id', sa.Uuid(), nullable=False),
        sa.Column('attempts', sa.SmallInteger(), server_default=sa.text('0'), nullable=False),
        sa.Column('next_attempt_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('leased_until', sa.DateTime(timezone=True), nullable=True),
        sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['event_id'], ['demand_events.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('event_id'),
    )
    op.create_index('ix_event_outbox_waiting', 'event_outbox', ['next_attempt_at'], postgresql_where=sa.text('sent_at IS NULL'))

    # A demo never holds an area with real people.
    op.execute(
        """
        CREATE FUNCTION keep_live_areas_out_of_demo() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF NOT NEW.is_synthetic
                AND EXISTS (SELECT 1 FROM deployment_mark)
            THEN
                RAISE EXCEPTION 'A demo holds only invented areas.';
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER keep_live_areas_out_of_demo
        BEFORE INSERT OR UPDATE ON communities
        FOR EACH ROW EXECUTE FUNCTION keep_live_areas_out_of_demo()
        """
    )


def downgrade():
    op.drop_table('event_outbox')
    op.drop_table('demand_events')
    op.drop_table('consumer_requests')
    op.drop_table('consent_records')
    op.drop_table('communities')
    op.execute('DROP FUNCTION keep_live_areas_out_of_demo()')
