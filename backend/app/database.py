import os

from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

load_dotenv()
DATABASE_URL=os.environ["DATABASE_URL"]
ENVIRONMENT=os.environ["ENVIRONMENT"]

IS_PRODUCTION=ENVIRONMENT=="production"

engine=create_async_engine(DATABASE_URL,echo=False, pool_pre_ping=True)

SessionLocal=async_sessionmaker(autocommit=False,autoflush=False,bind=engine)

class Base(DeclarativeBase):
    pass

async def get_db():
    async with SessionLocal() as db:
        yield db