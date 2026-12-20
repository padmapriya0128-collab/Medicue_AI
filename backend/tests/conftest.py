import os
import asyncio
from typing import AsyncGenerator, Generator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy import delete

# Override DATABASE_URL for tests before importing app modules
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_medicue.db"
os.environ["BACKEND_ENV"] = "test"
os.environ["SECRET_KEY"] = "test-secret-key-do-not-use-in-production"
os.environ["SESSION_COOKIE_SECURE"] = "false"
os.environ["CORS_ORIGINS"] = '["http://localhost:3000"]'

from app.core.database import engine, AsyncSessionLocal, Base  # noqa: E402
from app.models.user import User, PatientProfile, DoctorProfile, Session, Appointment, Case  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def event_loop() -> Generator:
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session", autouse=True)
async def setup_database() -> AsyncGenerator:
    """Create all tables once at session start."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture
async def clean_tables() -> AsyncGenerator:
    """Delete all rows from all tables before each test."""
    async with AsyncSessionLocal() as session:
        for table in reversed(Base.metadata.sorted_tables):
            await session.execute(delete(table))
        await session.commit()
    yield


@pytest.fixture
async def db_session(clean_tables: None) -> AsyncGenerator[AsyncSession, None]:
    """Provide a database session for tests that need direct DB access."""
    async with AsyncSessionLocal() as session:
        yield session


@pytest.fixture
async def client(clean_tables: None) -> AsyncGenerator[AsyncClient, None]:
    """Create an async HTTP test client with clean tables."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac