"""add need phrases

Revision ID: a4d8c1e65b20
Revises: b7e42f9d1c60
Create Date: 2026-12-24 14:10:00

"""
from alembic import op
import sqlalchemy as sa

revision = 'a4d8c1e65b20'
down_revision = 'b7e42f9d1c60'
branch_labels = None
depends_on = None


def upgrade():
    op.create_unique_constraint('uq_demand_events_kind', 'demand_events', ['id', 'is_synthetic'])
    op.create_table(
        'need_phrases',
        sa.Column('event_id', sa.Uuid(), nullable=False),
        sa.Column('is_synthetic', sa.Boolean(), nullable=False),
        sa.Column('text', sa.String(length=280), nullable=False),
        sa.CheckConstraint('is_synthetic', name='ck_need_phrases_invented'),
        sa.CheckConstraint("btrim(text) <> ''", name='ck_need_phrases_text'),
        sa.ForeignKeyConstraint(['event_id', 'is_synthetic'], ['demand_events.id', 'demand_events.is_synthetic'], name='fk_need_phrases_event', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('event_id')
    )


def downgrade():
    op.drop_table('need_phrases')
    op.drop_constraint('uq_demand_events_kind', 'demand_events', type_='unique')
