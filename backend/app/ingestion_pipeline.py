import asyncio
import logging

from arq import Retry
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert

from app.chunking import IChunking
from app.document_status_publisher import DocumentStatusPublisher
from app.embeddings import IEmbedding
from app.enums import DocumentStatus
from app.file_storage import IFileStorage
from app.models import Document, DocumentChunk

logger=logging.getLogger(__name__)

MAX_JOB_TRIES=3

BASE_DELAY=5

class IngestionPipeline:
    """
    - Handles processing of document.
    """
    def __init__(self,document_id:int,document_status_publisher_client:DocumentStatusPublisher,chunking_client:IChunking,file_storage_client:IFileStorage,embedding_client:IEmbedding, job_try:int, db_client):
        self._document_id=document_id
        self._document_status_publisher_client=document_status_publisher_client
        self._chunking_client=chunking_client
        self._file_storage_client=file_storage_client
        self._embedding_client=embedding_client
        self._job_try=job_try
        self._db_client=db_client

    async def process_document(self):
        user_id=None
        try:
            # 1. Extract storage_key of the document from DB
            try:
                result=await self._extract_document_storage_key()
                logger.info("Extracted storage_key for document_id: %s", self._document_id)
            except Exception:
                logger.exception("Failed to extract storage_key for document_id: %s", self._document_id)
                raise
    
            if result is None:
                # document does not exist, means it got deleted after it was added 
                # and before worker could process it
                logger.info("storage_key does not exist for document_id: %s", self._document_id)
                return 
    
            storage_key, user_id=result
            # 2. Retrieve file from file storage
    
            try:
                file=await asyncio.to_thread(self._file_storage_client.get, storage_key)
    
                if file is None:
                    logger.error("File not found for document_id: %s", self._document_id)
                    return 
            except ValueError:
                logger.exception("Found invalid storage_key for document_id: %s in DB", self._document_id)
                raise
    
            # 3. Update document status
                    
            await self._update_document_status(
                DocumentStatus.PROCESSING
            )
    
            # 4. Publish document_status update
            await self._document_status_publisher_client.publish_document_status(
                user_id=user_id, 
                document_id=self._document_id,
                document_status=DocumentStatus.PROCESSING, 
                message="CHUNKING"
            )
            
            # 5. Extract chunks
            
            try:
                chunks=await asyncio.to_thread(self._chunking_client.extract_chunks,file)
            except Exception:
                logger.exception("Failed to extract text for document_id: %s", self._document_id)
                raise
            finally:
                file.close()
            # 6. Publish document_status
            await self._document_status_publisher_client.publish_document_status(
                user_id=user_id,
                document_id=self._document_id,
                document_status=DocumentStatus.PROCESSING,
                message="GENERATING_EMBEDDINGS"
            )
            # 7. Generate embeddings from chunks
            
            try:
                logger.info("Extracting embeddings for document_id: %s with %s chunks", self._document_id, len(chunks))
                embeddings=await self._extract_embeddings(chunks)
                
            except Exception:
                logger.exception("Failed to extract embeddings for document_id: %s", self._document_id)
                raise Retry(defer=self._job_try*BASE_DELAY)
    
            logger.info("Extracted embeddings for document_id: %s", self._document_id)
            # 8. Publish document_status
            await self._document_status_publisher_client.publish_document_status(
                user_id=user_id,
                document_id=self._document_id,
                document_status=DocumentStatus.PROCESSING,
                message="SAVING_CHUNKS"
            )
            # 9. Save chunks and embeddings in DB
            
            try:
                await self._save_document_chunk_details(chunks, embeddings)
            except Exception:
                logger.exception("Failed to save chunks and embeddings for document_id: %s", self._document_id)
                raise Retry(defer=self._job_try*BASE_DELAY)
    
            # 10. Update document status to COMPLETED
            
            await self._update_document_status(
                DocumentStatus.COMPLETED
            )
    
            # 11. Publish document_status
            await self._document_status_publisher_client.publish_document_status(
                user_id=user_id,
                document_id=self._document_id,
                document_status=DocumentStatus.COMPLETED,
            )
    
            logger.info("Saved chunks and embeddings for document_id: %s", self._document_id)
    
        except asyncio.CancelledError:
            logger.exception("Task cancelled for document_id=%s, attempt=%s", self._document_id, self._job_try)
            raise
    
        except Exception:
            logger.exception("Processing failed for document_id=%s, attempt=%s", self._document_id, self._job_try)
            if self._job_try==MAX_JOB_TRIES:
                await self._update_document_status(
                    DocumentStatus.FAILED
                )
                if user_id:
                    await self._document_status_publisher_client.publish_document_status(
                        user_id=user_id,
                        document_id=self._document_id,
                        document_status=DocumentStatus.FAILED,
                    )
            raise

    async def _extract_document_storage_key(self)->tuple | None:
            """
            - Returns the document storage_key and user_id for a given document ID from db
            - Returns None if document does not exist
            """
            async with self._db_client() as db:
                result=await db.execute(select(Document.stored_file_name, Document.user_id).where(Document.id==self._document_id))
                result=result.one_or_none()
    
                if result is None:
                    return None
    
                storage_key, user_id=result
                
                return (storage_key, user_id)
    
    async def _update_document_status(self,status:DocumentStatus):
        """Updates document status to provided status in db
        """
        async with self._db_client() as db:
            await db.execute(text("""
            UPDATE Documents 
            SET document_status=:status 
            WHERE id=:id 
            """),{
                "id":self._document_id,
                "status":status
            })
            await db.commit()

    async def _save_document_chunk_details(self,chunks,embeddings):
        """
        Stores document chunk details[chunk, embedding] of a given document id in document_chunks
        """

        document_chunk_details=[]
        for chunk_index, (chunk,embedding) in enumerate(zip(chunks, embeddings)):
            document_chunk_details.append(
                {
                    "document_id":self._document_id,
                    "chunk_index":chunk_index,
                    "content":chunk.text,
                    "embedding":embedding,
                    "page_no":chunk.metadata.page_start,
                    "section_title":chunk.metadata.section_path[-1] if chunk.metadata.section_path else None,
                    "bboxes":chunk.metadata.bboxes
                }
            )


        async with self._db_client() as db:

            await db.execute(insert(DocumentChunk).values(document_chunk_details).
            on_conflict_do_nothing(index_elements=["document_id","chunk_index"]))

            await db.commit()

    async def _extract_embeddings(self,chunks):
        """
        - Extracts embeddings from each chunk
        """
        chunk_texts=[]
        for chunk in chunks:
            chunk_texts.append(chunk.text)

        embeddings=await self._embedding_client.generate_embeddings(chunk_texts)

        return embeddings
        