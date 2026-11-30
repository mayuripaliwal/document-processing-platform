import asyncio
from sqlalchemy import text
from app.database import SessionLocal

async def main():
    async with SessionLocal() as db:
        await db.execute(
            text("CREATE EXTENSION IF NOT EXISTS vector")
        )
        await db.commit()
    print("pgvector extension enabled")

if __name__=="__main__":
    asyncio.run(main())