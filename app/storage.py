"""SQLAlchemy-backed database support for PostgreSQL (Railway) and SQLite (local)."""
import os
from sqlalchemy import create_engine, Column, String, Text, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker

url = os.getenv('DATABASE_URL', 'sqlite:///./truth_ai.sqlite3')
if url.startswith('postgres://'):
    url = 'postgresql+psycopg://' + url[len('postgres://'):]
elif url.startswith('postgresql://'):
    url = 'postgresql+psycopg://' + url[len('postgresql://'):]
engine = create_engine(url, pool_pre_ping=True, connect_args={'check_same_thread': False} if url.startswith('sqlite:') else {})
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
Base = declarative_base()

class Case(Base):
    __tablename__ = 'cases'
    id = Column(String(36), primary_key=True)
    title = Column(String(150), nullable=False)
    created_at = Column(String(40), nullable=False)

class Claim(Base):
    __tablename__ = 'claims'
    id = Column(String(36), primary_key=True)
    case_id = Column(String(36), ForeignKey('cases.id'), nullable=False, index=True)
    text = Column(Text, nullable=False)
    source = Column(String(300), nullable=False)
    review_status = Column(String(30), nullable=False, default='unverified')
    reviewed_reason = Column(Text, nullable=True)
    created_at = Column(String(40), nullable=False)

def init_db():
    Base.metadata.create_all(engine)
