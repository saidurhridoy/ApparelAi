from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy.pool import StaticPool, NullPool
import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./app.db")

# Managed Postgres providers hand out "postgres://" URLs; SQLAlchemy needs a real driver.
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)


def _make_engine():
    if DATABASE_URL.startswith("sqlite"):
        return create_engine(
            DATABASE_URL,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool if ":memory:" in DATABASE_URL else None,
        )
    # Serverless: a warm function handles many requests, so keeping a
    # tiny pool is what makes the difference between a 2 ms query and a 2 s TLS
    # connect to the pooler. Opening a fresh connection per request was adding ~2 s
    # to every call and pushing the web proxy hop past the gateway timeout
    # (FUNCTION_INVOCATION_FAILED in the browser).
    # Platform-provided markers tell us we are running inside a serverless function.
    serverless = bool(os.getenv("VERCEL") or os.getenv("AWS_LAMBDA_FUNCTION_NAME"))
    kwargs = dict(pool_pre_ping=True, pool_recycle=1800)
    if serverless:
        kwargs.update(
            pool_size=2,          # per warm instance; capped well below the pooler limit
            max_overflow=2,
            pool_timeout=10,
            connect_args={"connect_timeout": 8, "keepalives": 1,
                          "keepalives_idle": 30, "keepalives_interval": 10},
        )
    else:
        kwargs.update(pool_size=5, max_overflow=5)
    return create_engine(DATABASE_URL, **kwargs)


engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False},
                       poolclass=StaticPool) if DATABASE_URL.startswith("sqlite") and ":memory:" in DATABASE_URL     else _make_engine()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# No network I/O at import time on purpose. A connect or DDL statement inside
# module init makes the whole function fail to load, and a serverless platform
# reports that as an opaque FUNCTION_INVOCATION_FAILED for whichever request
# happened to trigger the cold start - which is exactly the intermittent
# "server error" users saw on product create. Schema creation is now explicit
# (ensure_schema) and never allowed to take a request down with it.
_schema_checked = False


def ensure_schema(force: bool = False) -> bool:
    """Create missing tables once per process. Never raises.

    On serverless the schema is created deliberately (AUTO_CREATE_SCHEMA=1) rather
    than on every cold start; a managed Postgres already carries the schema, and
    re-running DDL with a 2 s cross-region connect is wasted time inside the
    instance-init budget.
    """
    global _schema_checked
    if _schema_checked and not force:
        return True
    import logging

    try:
        Base.metadata.create_all(bind=engine)
        _schema_checked = True
        return True
    except Exception as exc:  # pragma: no cover - depends on the live database
        logging.getLogger("ai-merchandiser-bd").warning(
            "schema check failed (%s): %s", type(exc).__name__, str(exc).split("\n")[0][:200]
        )
        return False


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
