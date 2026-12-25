import json
from abc import ABC, abstractmethod

from arq import ArqRedis

from app.enums import DocumentStatus


class DocumentStatusPublisher(ABC):
    @abstractmethod
    async def publish_document_status(self,user_id:int,document_id:int, document_status:DocumentStatus,message:str|None=None):
        pass

class RedisDocumentStatusPublisher(DocumentStatusPublisher):
    def __init__(self,redis_client:ArqRedis):
        self._redis_client=redis_client
    async def publish_document_status(self,user_id:int,document_id:int,document_status:DocumentStatus,message:str|None=None):
        channel=f"user:{user_id}:document:{document_id}"
        if message:
            event={
                "document_id":document_id,
                "document_status":document_status.value,
                "message":message,
            }
        else:
            event={
                "document_id":document_id,
                "document_status":document_status.value,
            }
        await self._redis_client.publish(
            channel,
            json.dumps(event)
        )
