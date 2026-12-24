"""add catalog

Revision ID: b7e42f9d1c60
Revises: e3a9c7d25f14
Create Date: 2026-12-24 12:21:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'b7e42f9d1c60'
down_revision = 'e3a9c7d25f14'
branch_labels = None
depends_on = None


class Geography(sa.types.UserDefinedType):
    cache_ok = True

    def get_col_spec(self, **_):
        return 'geography(Point,4326)'


def add_postgis():
    """Add PostGIS if it is missing, or say what someone has to do."""
    connection = op.get_bind()

    if connection.scalar(sa.text("SELECT 1 FROM pg_extension WHERE extname = 'postgis'")):
        return

    try:
        with connection.begin_nested():
            op.execute('CREATE EXTENSION postgis')
    except sa.exc.DBAPIError as error:
        raise RuntimeError(
            'The catalog needs PostGIS, and this database role could not add it. '
            'Nothing was changed. Install PostGIS on the server, run '
            '"CREATE EXTENSION postgis" in this database as an administrator, '
            'and then upgrade again.'
        ) from error


def upgrade():
    add_postgis()

    op.create_table(
        'businesses',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('community_id', sa.Integer(), nullable=False),
        sa.Column('is_synthetic', sa.Boolean(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("name = btrim(name) AND name <> ''", name='ck_businesses_name'),
        sa.CheckConstraint("status IN ('active', 'closed')", name='ck_businesses_status'),
        sa.ForeignKeyConstraint(['community_id', 'is_synthetic'], ['communities.id', 'communities.is_synthetic'], name='fk_businesses_community'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('id', 'is_synthetic', name='uq_businesses_kind')
    )
    op.create_index('ix_businesses_community', 'businesses', ['community_id'], unique=False)
    op.create_index('uq_businesses_invented_name', 'businesses', ['community_id', 'name'], unique=True, postgresql_where=sa.text('is_synthetic'))

    op.create_table(
        'business_locations',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('business_id', sa.Integer(), nullable=False),
        sa.Column('is_synthetic', sa.Boolean(), nullable=False),
        sa.Column('latitude', sa.Double(), nullable=False),
        sa.Column('longitude', sa.Double(), nullable=False),
        sa.Column('point', Geography(), sa.Computed('geography(st_setsrid(st_makepoint(longitude, latitude), 4326))', persisted=True), nullable=False),
        sa.Column('service_radius_meters', sa.Integer(), nullable=True),
        sa.Column('hours_confirmed_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint('latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180', name='ck_business_locations_point'),
        sa.CheckConstraint('service_radius_meters BETWEEN 0 AND 200000', name='ck_business_locations_radius'),
        sa.ForeignKeyConstraint(['business_id', 'is_synthetic'], ['businesses.id', 'businesses.is_synthetic'], name='fk_business_locations_business', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('id', 'is_synthetic', name='uq_business_locations_kind')
    )
    op.create_index('ix_business_locations_business', 'business_locations', ['business_id'], unique=False)
    op.create_index('ix_business_locations_point', 'business_locations', ['point'], unique=False, postgresql_using='gist')

    op.create_table(
        'catalog_offerings',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('location_id', sa.Integer(), nullable=False),
        sa.Column('is_synthetic', sa.Boolean(), nullable=False),
        sa.Column('category', sa.String(length=20), nullable=False),
        sa.Column('price_cents', sa.Integer(), nullable=True),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('needs_met', postgresql.ARRAY(sa.String(length=20)), nullable=False),
        sa.Column('needs_not_met', postgresql.ARRAY(sa.String(length=20)), nullable=False),
        sa.Column('availability', sa.String(length=20), nullable=False),
        sa.Column('source', sa.String(length=20), nullable=False),
        sa.Column('confirmed_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("availability IN ('available', 'unavailable', 'unknown')", name='ck_catalog_offerings_availability'),
        sa.CheckConstraint("category IN ('meals', 'coffee', 'groceries', 'shopping', 'personal_care', 'repairs', 'study_space', 'sports', 'entertainment', 'transport', 'other')", name='ck_catalog_offerings_category'),
        sa.CheckConstraint("currency = 'USD'", name='ck_catalog_offerings_currency'),
        sa.CheckConstraint("needs_met <@ ARRAY['delivery', 'group_friendly', 'outdoor', 'outlets', 'quiet', 'student_discount', 'vegetarian', 'walkable', 'wifi']::varchar[] AND needs_not_met <@ ARRAY['delivery', 'group_friendly', 'outdoor', 'outlets', 'quiet', 'student_discount', 'vegetarian', 'walkable', 'wifi']::varchar[] AND NOT needs_met && needs_not_met", name='ck_catalog_offerings_needs'),
        sa.CheckConstraint("source <> 'simulator' OR is_synthetic", name='ck_catalog_offerings_simulator'),
        sa.CheckConstraint("source IN ('owner', 'simulator')", name='ck_catalog_offerings_source'),
        sa.CheckConstraint('price_cents BETWEEN 0 AND 10000000', name='ck_catalog_offerings_price'),
        sa.ForeignKeyConstraint(['location_id', 'is_synthetic'], ['business_locations.id', 'business_locations.is_synthetic'], name='fk_catalog_offerings_location', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_catalog_offerings_location', 'catalog_offerings', ['location_id', 'category'], unique=False)

    op.create_table(
        'opening_exceptions',
        sa.Column('location_id', sa.Integer(), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('opens', sa.Time(), nullable=True),
        sa.Column('closes', sa.Time(), nullable=True),
        postgresql.ExcludeConstraint((sa.text("int8range(location_id::bigint * 8640000000 + (day - DATE '2000-01-01') * 86400::bigint + COALESCE(EXTRACT(epoch FROM opens), 0)::bigint, location_id::bigint * 8640000000 + (day - DATE '2000-01-01') * 86400::bigint + CASE WHEN closes > opens THEN EXTRACT(epoch FROM closes)::bigint ELSE 86400 END)"), '&&'), using='gist', name='ex_opening_exceptions_overlap'),
        sa.CheckConstraint("day BETWEEN '2000-01-01' AND '2199-12-31'", name='ck_opening_exceptions_day'),
        sa.CheckConstraint("opens < '24:00' AND closes < '24:00'", name='ck_opening_exceptions_midnight'),
        sa.CheckConstraint('(opens IS NULL) = (closes IS NULL)', name='ck_opening_exceptions_hours'),
        sa.ForeignKeyConstraint(['location_id'], ['business_locations.id'], name='fk_opening_exceptions_location', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_opening_exceptions_location', 'opening_exceptions', ['location_id', 'day'], unique=False)

    op.create_table(
        'opening_intervals',
        sa.Column('location_id', sa.Integer(), nullable=False),
        sa.Column('weekday', sa.SmallInteger(), nullable=False),
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('opens', sa.Time(), nullable=True),
        sa.Column('closes', sa.Time(), nullable=True),
        postgresql.ExcludeConstraint((sa.text('int8range(location_id::bigint * 604800 + weekday * 86400 + COALESCE(EXTRACT(epoch FROM opens), 0)::bigint, location_id::bigint * 604800 + weekday * 86400 + CASE WHEN closes > opens THEN EXTRACT(epoch FROM closes)::bigint ELSE 86400 END)'), '&&'), using='gist', name='ex_opening_intervals_overlap'),
        sa.CheckConstraint("opens < '24:00' AND closes < '24:00'", name='ck_opening_intervals_midnight'),
        sa.CheckConstraint('(opens IS NULL) = (closes IS NULL)', name='ck_opening_intervals_hours'),
        sa.CheckConstraint('weekday BETWEEN 0 AND 6', name='ck_opening_intervals_weekday'),
        sa.ForeignKeyConstraint(['location_id'], ['business_locations.id'], name='fk_opening_intervals_location', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_opening_intervals_location', 'opening_intervals', ['location_id'], unique=False)


def downgrade():
    op.drop_table('opening_intervals')
    op.drop_table('opening_exceptions')
    op.drop_table('catalog_offerings')
    op.drop_table('business_locations')
    op.drop_table('businesses')
    # PostGIS stays, because something else may use it by now.
