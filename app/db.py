from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    pass


class Database:
    def __init__(self, url: str):
        parsed = make_url(url)
        if parsed.drivername in ("postgres", "postgresql"):
            parsed = parsed.set(drivername="postgresql+psycopg")
        options = {"pool_pre_ping": True, "hide_parameters": True}
        if parsed.drivername == "postgresql+psycopg":
            # Transaction poolers may change server sessions between queries.
            options["connect_args"] = {"prepare_threshold": None}
            options.update(pool_size=4, max_overflow=0, pool_timeout=3)
        if parsed.get_backend_name() == "sqlite" and parsed.database in ("", None, ":memory:"):
            options.update(poolclass=StaticPool, connect_args={"check_same_thread": False})
        self.engine = create_engine(parsed, **options)
        if parsed.get_backend_name() == "sqlite":
            event.listen(self.engine, "connect", self._enable_sqlite_foreign_keys)
        self.session = sessionmaker(self.engine, expire_on_commit=False)

    @staticmethod
    def _enable_sqlite_foreign_keys(connection, _) -> None:
        connection.execute("PRAGMA foreign_keys=ON")
