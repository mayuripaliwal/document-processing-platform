from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import RowMapping
from sqlalchemy.ext.asyncio import AsyncSession

from app.enums import DocumentStatus


async def getRetrievedResults(db:AsyncSession,user_id:int, document_id:int,query_embedding:list[float],query:str,rrf_rank_constant:int=60,similarity_threshold:float=0.7,top_k:int=10)->list[RowMapping]:
    """
    - Returns retrieved results from db for given user_id,document_id, query_embedding and query.
    """
    result=await db.execute(
        text(
            """
            with semantic_chunks as (
                SELECT dc.id as chunk_id,
                row_number() over (
                    order by dc.embedding <=>  CAST(:query_embedding as vector) ASC,
                    dc.id ASC
                ) as rn
                FROM document_chunks as dc
                JOIN documents as d
                ON d.id=dc.document_id
                WHERE d.user_id=:user_id 
                AND d.id=:document_id 
                AND d.document_status=:status
                AND dc.embedding <=>  CAST(:query_embedding as vector) <= :similarity_threshold
                ORDER BY rn ASC
                LIMIT :top_k
            ),
            text_chunks as (
                SELECT dc.id as chunk_id,
                row_number() over (
                    order by ts_rank (
                        to_tsvector('english',dc.content),
                        websearch_to_tsquery('english',:query)
                    ) DESC,
                    dc.id ASC
                ) as rn
                FROM document_chunks as dc
                JOIN documents as d
                ON d.id=dc.document_id
                WHERE d.user_id=:user_id 
                AND d.id=:document_id 
                AND d.document_status=:status
                AND to_tsvector('english', dc.content)
                @@websearch_to_tsquery('english', :query)
                ORDER BY rn ASC
                LIMIT :top_k
            )
            SELECT
            dc.id as chunk_id,
            dc.content,
            dc.page_no,
            dc.section_title,
            dc.bboxes,
            dc.chunk_index

            FROM semantic_chunks sc
            FULL OUTER JOIN text_chunks tc
            ON sc.chunk_id=tc.chunk_id

            JOIN document_chunks dc
            ON dc.id=coalesce(sc.chunk_id, tc.chunk_id)

            ORDER BY coalesce(1.0/(:rrf_rank_constant+sc.rn), 0)+coalesce(1.0/(:rrf_rank_constant+tc.rn),0) DESC
            LIMIT :top_k
            """
        ),{
            "user_id":user_id,
            "document_id":document_id,
            "query_embedding":query_embedding,
            "status":DocumentStatus.COMPLETED,
            "query":query,
            "rrf_rank_constant":rrf_rank_constant,
            "similarity_threshold":similarity_threshold,
            "top_k":top_k
        }
    )

    result=result.mappings().all()

    return result