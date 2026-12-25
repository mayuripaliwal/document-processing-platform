# Background worker for processing an uploaded document
import asyncio
import logging
import os
import sys
from contextlib import asynccontextmanager

import boto3
import psutil
from arq.connections import RedisSettings
from arq.worker import create_worker
from dotenv import load_dotenv
from fastapi import FastAPI

from app.chunking import LocalChunking
from app.database import SessionLocal
from app.document_status_publisher import RedisDocumentStatusPublisher
from app.embeddings import APIEmbedding, LocalEmbedding
from app.estimate_tokens import estimate_tokens
from app.file_storage import FILE_STORAGE_DIR, LocalStorage, ObjectStorage
from app.ingestion_pipeline import IngestionPipeline

load_dotenv()

REDIS_URL=os.environ["REDIS_URL"]

IS_PRODUCTION=os.environ["ENVIRONMENT"]=="production"

logger=logging.getLogger(__name__)

if sys.platform=="win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

MAX_JOB_TRIES=3

BASE_DELAY=5

@asynccontextmanager
async def lifespan(app: FastAPI):
    # start the worker
    worker=create_worker(
        WorkerSettings,
        poll_delay=10,
        health_check_interval=300
    )
    app.state.worker_task=asyncio.create_task(
        worker.async_run()
    )
    try:
        yield
    finally:
        app.state.worker_task.cancel()

        try:
            await app.state.worker_task
        except asyncio.CancelledError:
            pass
        finally:
            await worker.close()

app=FastAPI(lifespan=lifespan)

@app.get('/')
async def home():
    return {
        "status":"ok"
    }

def log_memory(stage:str):
    """
    - Logs process memory
    """
    process=psutil.Process(os.getpid())

    memory_mb=process.memory_info().rss/(1024*1024)

    logger.info("[MEMORY] [%s] RSS: %.2f MB",stage,memory_mb)

async def process_document(ctx,document_id:int):
    """
    - Extracts document text from the document for a given document_id
    - Stores its text chunks in document_chunks table
    """    
    pipeline:IngestionPipeline=IngestionPipeline(
        document_id=document_id,
        document_status_publisher_client=ctx['document_status_publisher_client'],
        chunking_client=ctx['chunking_client'],
        embedding_client=ctx['embedding_client'],
        file_storage_client=ctx['file_storage'],
        job_try=ctx['job_try'],
        db_client=ctx['db_client']
    )
    await pipeline.process_document()

async def startup(ctx):
    logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s %(funcName)s: %(message)s",level=logging.INFO)
    
    logger.info("Started ARQ Worker")

    try:
        ctx['db_client']=SessionLocal
        ctx["chunking_client"]=LocalChunking(estimate_tokens)
        ctx["document_status_publisher_client"]=RedisDocumentStatusPublisher(
            redis_client=ctx['redis']
        )
    
        if IS_PRODUCTION:
            ctx["embedding_client"]=APIEmbedding()
            # s3_client for ObjectStorage
            s3_client=boto3.client(
                "s3",
                endpoint_url=os.environ["SUPABASE_S3_ENDPOINT"],
                region_name=os.environ["SUPABASE_S3_REGION"],
                aws_access_key_id=os.environ["SUPABASE_ACCESS_KEY_ID"],
                aws_secret_access_key=os.environ["SUPABASE_SECRET_ACCESS_KEY"]
            )
            ctx["s3_client"]=s3_client
            ctx["file_storage"]=ObjectStorage(s3_client)
        else:
            ctx["embedding_client"]=await asyncio.to_thread(LocalEmbedding)
            logger.info("Embedding client loaded")
            log_memory("After loading embedding client")
            ctx["file_storage"]= LocalStorage(FILE_STORAGE_DIR)
    except Exception:
        logger.exception("Failed to initialize worker dependencies.")
        raise
    
async def shutdown(ctx):
    if IS_PRODUCTION:
        ctx["s3_client"].close()

    logger.info("Stopped ARQ Worker")

class WorkerSettings:
    functions=[process_document]
    on_startup=startup
    on_shutdown=shutdown
    redis_settings=RedisSettings.from_dsn(
        REDIS_URL
    )
    job_timeout = 30 * 60
    max_tries=MAX_JOB_TRIES
    max_jobs=1