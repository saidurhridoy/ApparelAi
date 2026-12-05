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
    # Serverless (Vercel/Lambda): one process per invocation-ish, so do not hold a pool.
    # With a long-lived host a small pool is fine either way.
    serverless = bool(os.getenv("VERCEL") or os.getenv("AWS_LAMBDA_FUNCTION_NAME"))
    kwargs = dict(pool_pre_ping=True, pool_recycle=300)
    if serverless:
        kwargs["poolclass"] = NullPool
        kwargs["connect_args"] = {"connect_timeout": 10}
    else:
        kwargs.update(pool_size=5, max_overflow=5)
    return create_engine(DATABASE_URL, **kwargs)


engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False},
                       poolclass=StaticPool) if DATABASE_URL.startswith("sqlite") and ":memory:" in DATABASE_URL     else _make_engine()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
