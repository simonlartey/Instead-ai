"""add deployment mark

Revision ID: 8b41c7d92e05
Revises: 544fe5b70188
Create Date: 2026-12-23 23:58:10.114207

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '8b41c7d92e05'
down_revision = '544fe5b70188'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'deployment_mark',
        sa.Column('id', sa.SmallInteger(), autoincrement=False, nullable=False),
        sa.Column('mark', sa.String(length=20), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('id = 1', name='ck_deployment_mark_one_row'),
        sa.CheckConstraint("mark = 'demo'", name='ck_deployment_mark_demo'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.execute(
        """
        CREATE FUNCTION keep_deployment_mark() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'The demo mark is permanent.';
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER keep_deployment_mark
        BEFORE UPDATE OR DELETE OR TRUNCATE ON deployment_mark
        FOR EACH STATEMENT EXECUTE FUNCTION keep_deployment_mark()
        """
    )


def downgrade():
    # Removing the table would remove the mark, so a demo stops here.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM deployment_mark) THEN
                RAISE EXCEPTION 'The demo mark is permanent.';
            END IF;
        END;
        $$
        """
    )
    op.drop_table('deployment_mark')
    op.execute('DROP FUNCTION keep_deployment_mark()')
