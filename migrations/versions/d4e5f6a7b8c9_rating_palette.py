"""rating_palette

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-12-29 18:10:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d4e5f6a7b8c9"
down_revision: str | Sequence[str] | None = "c3d4e5f6a7b8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_GREEN = "#16A34A"
NEW_BLUE = "#0369A1"


def upgrade() -> None:
    """Убрать зелёный из seed-палитр рейтинга (FEAT-015)."""
    op.execute(
        "UPDATE rating_titles "
        f"SET color = '{NEW_BLUE}' "
        f"WHERE title = 'Любитель' AND color = '{OLD_GREEN}'"
    )
    op.execute(
        "UPDATE achievements "
        f"SET color = '{NEW_BLUE}' "
        f"WHERE code = 'FIRST_WORKOUT' AND color = '{OLD_GREEN}'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE rating_titles "
        f"SET color = '{OLD_GREEN}' "
        f"WHERE title = 'Любитель' AND color = '{NEW_BLUE}'"
    )
    op.execute(
        "UPDATE achievements "
        f"SET color = '{OLD_GREEN}' "
        f"WHERE code = 'FIRST_WORKOUT' AND color = '{NEW_BLUE}'"
    )
