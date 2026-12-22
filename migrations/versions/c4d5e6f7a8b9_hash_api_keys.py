"""hash_api_keys

Revision ID: c4d5e6f7a8b9
Revises: b8f2c1d4e5a6
Create Date: 2026-12-15 16:00:00.000000

API-ключи переводятся из plaintext в SHA-256 (hash-at-rest).
"""
from collections.abc import Sequence
import hashlib

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'c4d5e6f7a8b9'
down_revision: str | Sequence[str] | None = 'b8f2c1d4e5a6'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema: key -> key_hash, существующие ключи хешируются."""
    bind = op.get_bind()
    rows = bind.execute(sa.text('SELECT id, key FROM api_tokens')).fetchall()

    op.add_column('api_tokens', sa.Column('key_hash', sa.String(length=64), nullable=True))
    for row in rows:
        key_hash = hashlib.sha256(str(row.key).encode('utf-8')).hexdigest()
        bind.execute(
            sa.text('UPDATE api_tokens SET key_hash = :key_hash WHERE id = :id'),
            {'key_hash': key_hash, 'id': row.id},
        )

    op.alter_column('api_tokens', 'key_hash', nullable=False)
    op.create_index(
        op.f('ix_api_tokens_key_hash'), 'api_tokens', ['key_hash'], unique=True
    )
    op.drop_index('ix_api_tokens_key', table_name='api_tokens')
    op.drop_column('api_tokens', 'key')


def downgrade() -> None:
    """Downgrade schema.

    Восстановление plaintext невозможно: в колонку ``key`` копируется хеш.
    После downgrade старые ключи перестанут работать — их нужно перевыпустить
    или восстановить из резервной копии.
    """
    op.add_column('api_tokens', sa.Column('key', sa.String(length=64), nullable=True))
    op.execute('UPDATE api_tokens SET key = key_hash')
    op.alter_column('api_tokens', 'key', nullable=False)
    op.create_index(
        op.f('ix_api_tokens_key'), 'api_tokens', ['key'], unique=True
    )
    op.drop_index(op.f('ix_api_tokens_key_hash'), table_name='api_tokens')
    op.drop_column('api_tokens', 'key_hash')
