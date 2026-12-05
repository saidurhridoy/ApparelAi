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
    # Serverless (Vercel/Lambda): a warm function handles many requests, so keeping a
    # tiny pool is what makes the difference between a 2 ms query and a 2 s TLS
    # connect to the pooler. Opening a fresh connection per request was adding ~2 s
    # to every call and pushing the web proxy hop past the gateway timeout
    # (FUNCTION_INVOCATION_FAILED in the browser).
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

# Open the pool once at start-up so the first user request after a cold start does
# not pay for the TLS handshake (warm instances are reused for minutes on Vercel).
if not DATABASE_URL.startswith("sqlite"):
    try:
        engine.connect().close()
    except Exception:  # pragma: no cover - a bad URL must not stop the app booting;
        pass           # /health reports it instead of the whole function failing.


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
