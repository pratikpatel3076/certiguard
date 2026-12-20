"""Engine, sessions and table creation.

Create the database (from the backend folder):  python -m app.db.database
"""
from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine

from app import config
from app.db import models  # noqa: F401  (registers the tables)

_is_sqlite = config.DATABASE_URL.startswith("sqlite")

engine = create_engine(
    config.DATABASE_URL,
    # SQLite connections are single-thread by default; a web server needs more.
    connect_args={"check_same_thread": False} if _is_sqlite else {},
)

if _is_sqlite:
    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_connection, _record):
        # SQLite ignores foreign keys unless asked.
        dbapi_connection.execute("PRAGMA foreign_keys=ON")


def init_db():
    """Create the data folder and any missing tables (safe to run repeatedly)."""
    if _is_sqlite:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    SQLModel.metadata.create_all(engine)
    _add_missing_columns()


# Columns added to tables that already existed (create_all only makes new tables).
_NEW_COLUMNS = {"verification": {"user_id": "INTEGER REFERENCES user(id)", "actor": "VARCHAR"}}


def _add_missing_columns():
    if not _is_sqlite:
        return
    with engine.begin() as conn:
        for table, cols in _NEW_COLUMNS.items():
            have = {row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table})")}
            for name, ddl in cols.items():
                if have and name not in have:
                    conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")


def get_session():
    """Yield a session (ready to use as a FastAPI dependency)."""
    with Session(engine) as session:
        yield session


if __name__ == "__main__":
    init_db()
    print(f"Database ready: {config.DATABASE_URL}")
