from alembic import context

from app.core.db import Base, engine
from app import models  # noqa: F401  (registers the tables)

with engine.connect() as conn:
    context.configure(connection=conn, target_metadata=Base.metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()
