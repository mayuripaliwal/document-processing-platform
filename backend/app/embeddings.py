import asyncio
import os
from abc import ABC, abstractmethod

from dotenv import load_dotenv
from openai import AsyncOpenAI


class IEmbedding(ABC):
    """
    - Interface for embedding generation
    """
    MAX_CHUNKS=750
    @abstractmethod
    async def generate_embeddings(self, chunks:list[str])->list[list[float]]|None:
        """
        - Returns the embeddings for given chunks
        - Returns None if given more than `MAX_CHUNKS` chunks
        """
        pass
    @abstractmethod
    async def generate_query_embedding(self, query:str)->list[float]:
        """
        - Generate embedding for given query
        """
        pass

class LocalEmbedding(IEmbedding):
    """
    - Loads an embedding model and generates embeddings locally
    """
    def __init__(self):
        """
        Loads the embedding model for vector search
        """
        from fastembed import TextEmbedding
        
        self.model=TextEmbedding(
            model_name='sentence-transformers/all-MiniLM-L6-v2',
            threads=1
        )
        
    async def generate_embeddings(self, chunks:list[str])->list[list[float]]|None:
        """
        - Generates embeddings using local model
        """
        if len(chunks)>self.MAX_CHUNKS:
            raise ValueError(f"Maximum supported chunks: {self.MAX_CHUNKS}")
        embeddings=await asyncio.to_thread(self.model.embed,chunks, batch_size=1)

        return [embedding.tolist() for embedding in embeddings]

    async def generate_query_embedding(self, query:str)->list[float]:
        embedding=await asyncio.to_thread(lambda:next(self.model.query_embed(query)))

        return embedding.tolist()

class APIEmbedding(IEmbedding):
    """
    - Uses OpenAI embedding API to generate embeddings
    """

    def __init__(self):
        """
        - Loads the OpenAI API client for embedding generation
        """
        load_dotenv()
        self.client=AsyncOpenAI(
            api_key=os.environ["GEMINI_API_KEY"],
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/"
        )
        

    async def generate_embeddings(self, chunks:list[str])->list[list[float]]|None:
        """
        - Generates embeddings using gemini embedding api
        """
        if len(chunks)>self.MAX_CHUNKS:
            raise ValueError(f"Maximum supported chunks: {self.MAX_CHUNKS}")
            
        response=await self.client.embeddings.create(
            model=os.environ["GEMINI_EMBEDDING_MODEL"],
            input=chunks,
            dimensions=384,
            encoding_format='float'
        )

        return [item.embedding for item in response.data]

    async def generate_query_embedding(self, query:str)->list[float]:
        response=await self.client.embeddings.create(
            model=os.environ["GEMINI_EMBEDDING_MODEL"],
            input=query,
            dimensions=384,
            encoding_format='float'
        )

        return response.data[0].embedding