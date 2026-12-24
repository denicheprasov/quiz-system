from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
import os


def _normalize_database_url(url: str) -> str:
    url = url.strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    lowered = url.lower()
    if (
        ("supabase.co" in lowered or "supabase.com" in lowered)
        and "sslmode=" not in lowered
    ):
        url += ("&" if "?" in url else "?") + "sslmode=require"
    return url


DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
if DATABASE_URL:
    DATABASE_URL = _normalize_database_url(DATABASE_URL)
    IS_SQLITE = DATABASE_URL.startswith("sqlite")
else:
    DATA_DIR = os.environ.get(
        "DATA_DIR",
        os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
    )
    os.makedirs(DATA_DIR, exist_ok=True)
    DB_PATH = os.path.join(DATA_DIR, "quiz.db")
    DATABASE_URL = f"sqlite:///{DB_PATH}"
    IS_SQLITE = True

if IS_SQLITE:
    engine = create_engine(
        DATABASE_URL, connect_args={"check_same_thread": False}
    )
else:
    engine = create_engine(
        DATABASE_URL, pool_pre_ping=True, pool_recycle=300
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def new_session():
    from app.supabase_rest import SupabaseSession, supabase_enabled

    if supabase_enabled():
        return SupabaseSession()
    return SessionLocal()


def get_db():
    db = new_session()
    try:
        yield db
    finally:
        db.close()
