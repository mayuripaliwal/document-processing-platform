import os
from pathlib import Path

import pytest
import pytest_asyncio
from app.database import get_db
from app.file_storage import LocalStorage
from app.main import app
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

TEST_DATABASE_URL=os.environ["TEST_DATABASE_URL"]

test_engine=create_async_engine(TEST_DATABASE_URL,echo=False)


TestSessionLocal=async_sessionmaker(bind=test_engine,autoflush=False)

async def override_get_db():
    async with TestSessionLocal() as db:
        yield db

@pytest.fixture
def client(tmp_path, monkeypatch):
    """
    - Provides a test client `client`
    - Overrides `get_db` to `override_get_db` which provides a test db session
    """
    app.dependency_overrides[get_db]=override_get_db

    with TestClient(app) as client:
        app.state.file_storage=LocalStorage(tmp_path)
        yield client

    app.dependency_overrides.clear()

@pytest_asyncio.fixture(autouse=True)
async def cleanup_db():
    """
    - Deletes all rows from Document and Users table after each test.
    - After deletion, rows start from id=1
    """
    yield
    async with TestSessionLocal() as db:
        await db.execute(text("TRUNCATE TABLE documents, users RESTART IDENTITY CASCADE"))
        await db.commit()

@pytest.fixture
def test_pdf():
    pdf_path=Path(__file__).parent/"test_pdf.pdf"

    return pdf_path.read_bytes()

@pytest_asyncio.fixture
async def db_session():
    async with TestSessionLocal() as db:
        yield db

@pytest.fixture
def test_session_local():
    return TestSessionLocal
