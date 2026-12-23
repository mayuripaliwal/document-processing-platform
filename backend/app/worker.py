# Background worker for processing an uploaded document
import asyncio
import json
import logging
import os
import sys
from contextlib import asynccontextmanager
from typing import BinaryIO

import boto3
import psutil
import pymupdf
from arq import Retry
from arq.connections import RedisSettings
from arq.worker import create_worker
from dotenv import load_dotenv
from fastapi import FastAPI
from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert

from app.database import SessionLocal
from app.embeddings import APIEmbedding, IEmbedding, LocalEmbedding
from app.estimate_tokens import estimate_tokens
from app.models import Document, DocumentChunk, DocumentStatus
from app.storage import FILE_STORAGE_DIR, IFileStorage, LocalStorage, ObjectStorage

load_dotenv()

REDIS_URL=os.environ["REDIS_URL"]

IS_PRODUCTION=True if os.environ["ENVIRONMENT"]=="production" else False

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

async def extract_document_storage_key(document_id:int)->tuple | None:
    """
    - Returns the document storage_key and user_id for a given document ID from db
    - Returns None if document does not exist
    """
    async with SessionLocal() as db:
        result=await db.execute(select(Document.stored_file_name, Document.user_id).where(Document.id==document_id))
        result=result.one_or_none()

        if result is None:
            return None

        storage_key, user_id=result
        
        return (storage_key, user_id)

async def extract_embeddings(chunks,embedding_client:IEmbedding):
    """
    - Extracts embeddings from each chunk
    """
    chunk_texts=[]
    for chunk in chunks:
        chunk_texts.append(chunk.text)

    embeddings=await embedding_client.generate_embeddings(chunk_texts)

    return embeddings

def extract_chunks(file:BinaryIO):
    """
    Returns chunks of max_size=400 from given file
    """
    MAX_TOKENS_PER_CHUNK=400
    log_memory("Before seeking file for chunking")
    file.seek(0)
    log_memory("After seeking file for chunking")

    with pymupdf.open(stream=file, filetype="pdf") as pdf:
        log_memory("Pymupdf opened file for chunking")
        
        chunks=pdf.to_chunks(
            max_tokens=MAX_TOKENS_PER_CHUNK,
            tokenizer=estimate_tokens
        )

    return chunks

async def save_document_chunk_details(document_id:int,chunks, embeddings:list[list[float]]):
    """
    Stores document chunk details[chunk, embedding] of a given document id in document_chunks
    """

    document_chunk_details=[]
    for chunk_index, (chunk,embedding) in enumerate(zip(chunks, embeddings)):
        document_chunk_details.append(
            {
                "document_id":document_id,
                "chunk_index":chunk_index,
                "content":chunk.text,
                "embedding":embedding,
                "page_no":chunk.metadata.page_start,
                "section_title":chunk.metadata.section_path[-1] if chunk.metadata.section_path else None,
                "bboxes":chunk.metadata.bboxes
            }
        )


    async with SessionLocal() as db:

        await db.execute(insert(DocumentChunk).values(document_chunk_details).
        on_conflict_do_nothing(index_elements=["document_id","chunk_index"]))

        await db.commit()

async def process_document(ctx,document_id:int):
    """
    - Extracts document text from the document for a given document_id
    - Stores its text chunks in document_chunks table
    """    
    channel=None
    try:
        # 1. Extract storage_key of the document from DB
        log_memory("Start process_document")
        try:
            result=await extract_document_storage_key(document_id)
            logger.info("Extracted storage_key for document_id: %s", document_id)
        except Exception:
            logger.exception("Failed to extract storage_key for document_id: %s", document_id)
            raise

        if result is None:
            # document does not exist, means it got deleted after it was added 
            # and before worker could process it
            logger.info("storage_key does not exist for document_id: %s", document_id)
            return 

        storage_key, user_id=result
        # 2. Retrieve file from file storage
        log_memory("Before retrieve file from file storage")

        try:
            file=await asyncio.to_thread(ctx["file_storage"].get, storage_key)

            if file is None:
                logger.error("File not found for document_id: %s", document_id)
                return 
        except ValueError:
            logger.exception("Found invalid storage_key for document_id: %s in DB", document_id)
            raise

        # 3. Update document status
        log_memory("After retrieve file from file storage")
                
        await updateDocumentStatus(
            document_id,
            DocumentStatus.PROCESSING
        )

        # 4. Publish document_status update using Redis pubsub
        log_memory("Before publish document_status update using Redis pubsub")
        redis= ctx['redis']
        channel=f"user:{user_id}:document:{document_id}"
        event={
            "document_id":document_id,
            "document_status":DocumentStatus.PROCESSING.value,
            "message":"CHUNKING"
        }
        await redis.publish(
            channel,
            json.dumps(event)
        )
        log_memory("After publish document_status update using Redis pubsub")
        
        # 5. Extract text and metadata from file for each chunk

        log_memory("Before chunking")
        
        try:
            chunks=await asyncio.to_thread(extract_chunks,file)
        except Exception:
            logger.exception("Failed to extract text for document_id: %s", document_id)
            raise Retry(defer=ctx["job_try"]*BASE_DELAY)
        finally:
            file.close()
        log_memory("After chunking")
        # 6. Update document_status through pubsub
        event={
            "document_id":document_id,
            "document_status":DocumentStatus.PROCESSING.value,
            "message":"GENERATING_EMBEDDINGS"
        }
        await redis.publish(
            channel,
            json.dumps(event)
        )
        # 7. Generate embeddings from chunks

        log_memory("Before generating embeddings")
        
        try:
            logger.info("Extracting embeddings for document_id: %s with %s chunks", document_id, len(chunks))
            embedding_client=ctx["embedding_client"]
            embeddings=await extract_embeddings(chunks, embedding_client)
            
        except Exception:
            logger.exception("Failed to extract embeddings for document_id: %s", document_id)
            raise Retry(defer=ctx["job_try"]*BASE_DELAY)

        log_memory("After generating embeddings")

        logger.info("Extracted embeddings for document_id: %s", document_id)
        # 8. Update document_status through pubsub
        event={
            "document_id":document_id,
            "document_status":DocumentStatus.PROCESSING.value,
            "message":"SAVING_CHUNKS"
        }
        await redis.publish(
            channel,
            json.dumps(event)
        )
        # 9. Save chunks and embeddings in DB
        log_memory("Before save chunks and embeddings in DB")
        
        try:
            await save_document_chunk_details(document_id,chunks, embeddings)
        except Exception:
            logger.exception("Failed to save chunks and embeddings for document_id: %s", document_id)
            raise Retry(defer=ctx["job_try"]*BASE_DELAY)

        # 10. Update document status to COMPLETED
        log_memory("After save chunks and embeddings in DB")
        
        await updateDocumentStatus(
            document_id,
            DocumentStatus.COMPLETED
        )

        # 11. Publish document_status update using redis pubsub
        event={
            "document_id":document_id,
            "document_status":DocumentStatus.COMPLETED.value
        }
        await redis.publish(
            channel,
            json.dumps(event)
        )

        logger.info("Saved chunks and embeddings for document_id: %s", document_id)

    except asyncio.CancelledError:
        logger.exception("Task cancelled for document_id=%s, attempt=%s", document_id, ctx["job_try"])
        raise

    except Exception:
        logger.exception("Processing failed for document_id=%s, attempt=%s", document_id, ctx["job_try"])
        if ctx["job_try"]==MAX_JOB_TRIES:
            await updateDocumentStatus(
                document_id,
                DocumentStatus.FAILED
            )
            if channel is not None:
                event={
                    "document_id":document_id,
                    "document_status":DocumentStatus.FAILED.value
                }
                await redis.publish(
                    channel,
                    json.dumps(event)
                )
        raise


async def updateDocumentStatus(document_id:int, status:DocumentStatus):
    """Updates document status to provided status in db
    """
    async with SessionLocal() as db:
        await db.execute(text("""
        UPDATE Documents 
        SET document_status=:status 
        WHERE id=:id 
        """),{
            "id":document_id,
            "status":status
        })
        await db.commit()

async def startup(ctx):
    logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s %(funcName)s: %(message)s",level=logging.INFO)
    
    logger.info("Started ARQ Worker")
    log_memory("Before loading embedding client")

    try:
    
        if IS_PRODUCTION:
            ctx["embedding_client"]=APIEmbedding()
        else:
            ctx["embedding_client"]=await asyncio.to_thread(LocalEmbedding)
    except Exception:
        logger.exception("Failed to initialize embedding client")
        raise
    logger.info("Embedding client loaded")
    log_memory("After loading embedding client")

    if IS_PRODUCTION:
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
        ctx["file_storage"]= LocalStorage(FILE_STORAGE_DIR)
    
    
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