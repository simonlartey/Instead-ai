"""add need vectors

Revision ID: e8c15b7a9d42
Revises: d3b7f05c29ae
Create Date: 2026-12-24 19:07:00

"""
from alembic import op
import sqlalchemy as sa

revision = 'e8c15b7a9d42'
down_revision = 'd3b7f05c29ae'
branch_labels = None
depends_on = None


class Vector(sa.types.UserDefinedType):
    cache_ok = True

    def get_col_spec(self, **_):
        return 'vector(384)'


def add_pgvector():
    """Add pgvector if it is missing, or say what someone has to do."""
    connection = op.get_bind()

    if connection.scalar(sa.text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")):
        return

    try:
        with connection.begin_nested():
            op.execute('CREATE EXTENSION vector')
    except sa.exc.DBAPIError as error:
        raise RuntimeError(
            'The vectors of sentences need pgvector, and this database role could '
            'not add it. Nothing was changed. Install pgvector on the server, run '
            '"CREATE EXTENSION vector" in this database as an administrator, '
            'and then upgrade again.'
        ) from error


def upgrade():
    add_pgvector()

    op.create_table(
        'need_vectors',
        sa.Column('event_id', sa.Uuid(), nullable=False),
        sa.Column('method', sa.String(length=40), nullable=False),
        sa.Column('vector', Vector(), nullable=False),
        sa.Column('made_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['event_id'], ['need_phrases.event_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('event_id')
    )


def downgrade():
    op.drop_table('need_vectors')
    # pgvector stays, because something else may use it by now.
