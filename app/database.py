"""
Database models and session management for PostgreSQL.
Stores metadata, audit logs, and user information.
"""

from datetime import datetime
from typing import AsyncGenerator
from sqlalchemy import Column, Integer, String, DateTime, Boolean, Text, ForeignKey, JSON
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import declarative_base, relationship

from app.config import settings
from app.logging import logger

Base = declarative_base()

# Create async engine
engine = create_async_engine(
    settings.database_url,
    echo=settings.is_debug,
    pool_pre_ping=True,
    pool_size=20,
    max_overflow=40,
)

# Create session factory
async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class User(Base):
    """User model for authentication and authorization."""
    
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), unique=True, index=True, nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    full_name = Column(String(255))
    department = Column(String(100))
    is_active = Column(Boolean, default=True)
    is_admin = Column(Boolean, default=False)
    ldap_dn = Column(String(500))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    queries = relationship("QueryAuditLog", back_populates="user")


class Document(Base):
    """Document metadata and tracking."""
    
    __tablename__ = "documents"
    
    id = Column(Integer, primary_key=True, index=True)
    file_path = Column(String(1000), unique=True, index=True, nullable=False)
    file_name = Column(String(500), nullable=False)
    file_type = Column(String(50))
    file_size = Column(Integer)
    file_hash = Column(String(64), index=True)
    owner = Column(String(255))
    department = Column(String(100), index=True)
    permissions = Column(JSON)
    extracted_text = Column(Text)
    metadata = Column(JSON)
    neo4j_node_id = Column(String(100))
    vector_id = Column(String(100))
    is_indexed = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_scanned_at = Column(DateTime)


class QueryAuditLog(Base):
    """Audit log for all queries and results."""
    
    __tablename__ = "query_audit_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    query_text = Column(Text, nullable=False)
    query_type = Column(String(50))
    results_count = Column(Integer)
    response_time_ms = Column(Integer)
    documents_accessed = Column(JSON)
    graph_hops = Column(Integer)
    is_successful = Column(Boolean, default=True)
    error_message = Column(Text)
    metadata = Column(JSON)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    
    # Relationships
    user = relationship("User", back_populates="queries")


class IngestionJob(Base):
    """Track document ingestion jobs."""
    
    __tablename__ = "ingestion_jobs"
    
    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(String(100), unique=True, index=True, nullable=False)
    job_type = Column(String(50))
    source_path = Column(String(1000))
    files_processed = Column(Integer, default=0)
    files_failed = Column(Integer, default=0)
    status = Column(String(50), index=True)
    error_message = Column(Text)
    metadata = Column(JSON)
    started_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency for getting database sessions.
    
    Yields:
        AsyncSession: Database session
    """
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception as e:
            await session.rollback()
            logger.error(f"Database error: {e}")
            raise
        finally:
            await session.close()


async def init_db() -> None:
    """Initialize database tables."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables created successfully")

