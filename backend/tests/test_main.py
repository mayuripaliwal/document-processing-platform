import asyncio
import sys

import pytest
import redis.asyncio as redis
from app import main, worker
from app.chunking import LocalChunking
from app.document_status_publisher import DocumentStatusPublisher
from app.enums import DocumentStatus
from app.estimate_tokens import estimate_tokens
from app.file_storage import LocalStorage
from app.schemas import AnswerPart, AnswerResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

if sys.platform=="win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
def create_user(client,email:str,password:str):
    """
    - Helper to create a User in db
    - Returns POST /signup API response
    """
    return client.post(
        '/signup',
        json={
            "email":email,
            "password":password
        }
    )
def login_user(client,email:str,password:str):
    """
    - Helper to login a User in db.
    - User must exist before calling login.
    - Returns POST /login API response
    """
    return client.post(
        '/login',
        json={
            "email":email,
            "password":password
        }
    )

def create_document(client, pdf_content=b"%PDF-1.\n Test PDF Content\n%%EOF"):
    """
    - Helper to create a mock document with name `test_pdf`
    """
    return client.post('/documents',files={
        "file":("test_pdf",pdf_content,"application/pdf")
    })

def test_signup(client):
    """
    - Test sign up is successful - 201
    - Test sign up with duplicate sign up is unsuccessful with status code - 409
    """
    assert create_user(client,"test@example.com","stringst").status_code==201

    assert create_user(client,"test@example.com","stringst").status_code==409

def test_login(client):
    """
    - Test login is successful - 200
    - Test login with wrong password - 401
    - Test login with wrong email - 404
    """

    assert create_user(client,"test@example.com","stringst").status_code==201

    response=login_user(client,"test@example.com","stringst")

    assert response.status_code==200

    assert response.cookies.get("access_token") is not None

    response=login_user(client,"test@example.com","wrong_password")

    assert response.status_code==401

    response=login_user(client,"wrong_email@example.com","stringst")

    assert response.status_code==404


def test_post_document(client, tmp_path):
    """
    - Test document upload is successful - 201
    - Test unauthenticated document upload fails with - 401
    - Test invalid document type, name and size fails with - 415/400/413
    """

    pdf_content=b"%PDF-1.\n Test PDF Content\n%%EOF"

    response=client.post('/documents',files={
        "file":("test.pdf",pdf_content,"application/pdf")
    })
    
    assert response.status_code==401

    saved_files=list(tmp_path.iterdir())
    
    assert len(saved_files)==0

    assert create_user(client,"test@example.com","stringst").status_code==201

    assert login_user(client,"test@example.com","stringst").status_code==200    

    response=client.post('/documents',files={
        "file":("test.pdf",pdf_content,"application/pdf")
    })

    assert response.status_code==201

    saved_files=list(tmp_path.iterdir())

    assert len(saved_files)==1

    assert saved_files[0].read_bytes()==pdf_content

    #Test invalid file name

    response=client.post('/documents',files={
        "file":("example/path.pdf",pdf_content,"application/pdf")
    })

    assert response.status_code==400

    #Test invalid file size

    local_file_storage=LocalStorage(tmp_path)

    large_pdf_content=b"a"*(local_file_storage.getMaxFileSize()+1)
    
    response=client.post('/documents',files={
        "file":("example.pdf",large_pdf_content,"application/pdf")
    })

    assert response.status_code==413

    #Test invalid file type
    
    response=client.post('/documents',files={
        "file":("example.pdf",pdf_content,"application/xml")
    })

    assert response.status_code==415

    saved_files=list(tmp_path.iterdir())

    assert len(saved_files)==1


def test_failed_post_document(client, tmp_path, monkeypatch):
    """
    - Tests failed document mocking failed db write and returns 500
    - Tests that created file is deleted
    """
    assert create_user(client,"test@example.com","stringst").status_code==201
    
    assert login_user(client,"test@example.com","stringst").status_code==200

    async def fail_create_document(**kwargs):
        raise RuntimeError("Simulated database failure")

    monkeypatch.setattr(main,"createDocument", fail_create_document)

    failed_response=create_document(client)

    assert failed_response.status_code==500

    saved_files=list(tmp_path.iterdir())
    
    assert len(saved_files)==0

def test_failed_save_document(client, tmp_path, monkeypatch):
    """
    - Tests failed document mocking file write error and returns 500
    """
    assert create_user(client,"test@example.com","stringst").status_code==201
    
    assert login_user(client,"test@example.com","stringst").status_code==200
    
    pdf_content=b"%PDF-1.\n Test PDF Content\n%%EOF"

    def fail_save_document(file,filename):
        raise OSError("Simulated disk failure")

    monkeypatch.setattr(main.app.state.file_storage,"save", fail_save_document)

    failed_response=client.post('/documents',files={
        "file":("test.pdf",pdf_content,"application/pdf")
    })

    assert failed_response.status_code==500

    saved_files=list(tmp_path.iterdir())
    
    assert len(saved_files)==0

def test_get_document(client,monkeypatch, tmp_path):
    """
    - Tests that unauthenticated access returns 401
    - Tests that a user can see all their documents 
    - Tests that a user can only see their documents
    """

    # Tests that unauthenticated access returns 401
    
    response=client.get('/documents')

    assert response.status_code==401

    # Tests that a user can see all their documents 

    assert create_user(client,"test@example.com","stringst").status_code==201
    
    assert login_user(client,"test@example.com","stringst").status_code==200

    response=client.get('/documents')

    assert response.status_code==200

    data=response.json()

    assert "documents" in data

    assert len(data["documents"])==0    

    response= create_document(client)

    assert response.status_code==201
    
    response=client.get('/documents')
    
    assert response.status_code==200

    data=response.json()

    assert "documents" in data

    assert len(data["documents"])==1 

    documents=data["documents"]

    assert len(documents[0])==5

    assert documents[0]["file_name"]=="test_pdf"

    assert documents[0]["document_status"]=="UPLOADED"

    # Tests that a user can only see their documents

    assert create_user(client,"another_user@example.com","stringst").status_code==201
        
    assert login_user(client,"another_user@example.com","stringst").status_code==200

    response=client.get('/documents')

    assert response.status_code==200

    data=response.json()

    assert "documents" in data

    assert len(data["documents"])==0

def test_delete_document(client,monkeypatch, tmp_path):
    """
    - Test successful document deletion
    - Test successful response even in case of file not exist on storage but exist in db
    - Test storage file deletion error
    """

    # Test successful document deletion

    assert create_user(client,"another_user@example.com","stringst").status_code==201
            
    assert login_user(client,"another_user@example.com","stringst").status_code==200

    response = create_document(client)

    assert response.status_code==201

    documents=list(tmp_path.iterdir())
    
    assert len(documents)==1

    document_id=1
    
    response=client.delete(f'/documents/{document_id}')

    assert response.status_code==204

    documents=list(tmp_path.iterdir())

    assert len(documents)==0

    # Test successful response even in case of file not exist on storage but exist in db

    response = create_document(client)
    
    assert response.status_code==201

    documents=list(tmp_path.iterdir())
    
    assert len(documents)==1

    documents[0].unlink()

    assert list(tmp_path.iterdir())==[]

    document_id=2
    
    response=client.delete(f'/documents/{document_id}')

    assert response.status_code==204

    documents=list(tmp_path.iterdir())

    assert len(documents)==0

    response=client.delete(f'/documents/{document_id}')
    
    assert response.status_code==404

    ## Test storage file deletion error

    response = create_document(client)
        
    assert response.status_code==201

    documents=list(tmp_path.iterdir())
    
    assert len(documents)==1

    document_id=3

    def fail_delete_document(storage_key):
        raise OSError("Failed to delete document")

    monkeypatch.setattr(main.app.state.file_storage,"delete", fail_delete_document)

    response=client.delete(f'/documents/{document_id}')
        
    assert response.status_code==500

    
def test_delete_db_document(client,tmp_path,monkeypatch):
    """
    - Test db file metadata deletion error
    """
    
    assert create_user(client,"another_user@example.com","stringst").status_code==201
            
    assert login_user(client,"another_user@example.com","stringst").status_code==200

    response = create_document(client)
            
    assert response.status_code==201

    documents=list(tmp_path.iterdir())
    
    assert len(documents)==1

    document_id=1

    async def fail_delete_document_db(document_id, user_id, db):
        raise SQLAlchemyError("Failed to delete document from db")

    monkeypatch.setattr(main,"deleteDocumentByID", fail_delete_document_db)

    response=client.delete(f'/documents/{document_id}')
        
    assert response.status_code==500

def test_get_document_file(client):
    """
    - Test that user can get only their document file
    """

    assert create_user(client, "user@example.com","stringst").status_code==201

    assert login_user(client, "user@example.com","stringst").status_code==200

    # create document

    pdf_content=b"%PDF-1.\n Test PDF Content\n%%EOF"

    response = create_document(client, pdf_content)

    assert response.status_code==201

    document_id=1

    response= client.get(f'/documents/{document_id}/file')

    assert response.status_code==200

    assert response.content==pdf_content

    assert response.headers["content-type"]=="application/pdf"

    assert response.headers["content-disposition"]=="inline"

    assert client.post('/logout').status_code==200

    assert create_user(client, "another_user@example.com","stringst").status_code==201
    
    assert login_user(client, "another_user@example.com","stringst").status_code==200

    response= client.get(f'/documents/{document_id}/file')
    
    assert response.status_code==404

@pytest.mark.asyncio
async def test_search_documents(client, test_pdf, test_session_local, db_session, monkeypatch):
    """
    - Tests the /search API
    - Mocks generate_answer to avoid calling LLM API
    - Mocks check_user_usage_quota to avoid redis client setup
    """
    assert create_user(client, "user@example.com","stringst").status_code==201
        
    assert login_user(client, "user@example.com","stringst").status_code==200

    # create document

    response = create_document(client, test_pdf)

    assert response.status_code==201

    # store chunks and embeddings

    REDIS_URL="redis://127.0.0.1:6379/0"

    redis_client=redis.from_url(
        REDIS_URL,
        decode_responses=True
    )

    class MockDocumentStatusPublisherClient(DocumentStatusPublisher):
        async def publish_document_status(self,user_id,document_id, document_status,message=None):
            print("Status published.")

    ctx={
        "file_storage":client.app.state.file_storage,
        "embedding_client":client.app.state.embedding_client,
        "chunking_client":LocalChunking(estimate_tokens),
        "job_try":1,
        "redis":redis_client,
        "document_status_publisher_client":MockDocumentStatusPublisherClient(),
        "db_client":test_session_local
    }

    document_id=1

    await worker.process_document(ctx, document_id)

    # verify worker added document_chunks and embeddings to database
    result=await db_session.execute(text(
        "SELECT COUNT(*) FROM document_chunks " \
        "WHERE document_id=:document_id"
        ),{
            "document_id":document_id,
        })

    result=result.scalar_one()

    assert result>0

    # verify worker updated document status
    result=await db_session.execute(text(
        "SELECT id FROM documents " \
        "WHERE id=:document_id " \
        "AND document_status=:status"
        ),{
            "document_id":document_id,
            "status":DocumentStatus.COMPLETED
        })

    result=result.scalar_one_or_none()

    assert result==document_id   

    answer_part="B-tree indexes organize database records." 
    section_title="Database Indexes"
    query="How do B-tree index work?"

    async def mock_generate_answer(query:str, search_results:list[dict[str, int | str]], groq_client):
        relevant_chunk_id=3
        return AnswerResponse(
            answer_parts=[
                AnswerPart(
                    text=answer_part,
                    citations=[relevant_chunk_id]
                ),
            ]
        )
        
    monkeypatch.setattr(main, "generate_answer", mock_generate_answer)

    async def mock_check_user_usage_quota(request, user_id):
        return True

    monkeypatch.setattr(main, "check_user_usage_quota", mock_check_user_usage_quota)    
    
    response=client.post(f"/documents/{document_id}/search",
    json={
        "query":query
    })

    assert response.status_code==200

    data=response.json()[0]

    assert "answer_part" in data

    assert data["answer_part"]==answer_part
    assert "citations" in data

    citations=data["citations"][0]

    assert len(citations)==4

    assert "page_no" in citations
    assert "section_title" in citations
    assert "bboxes" in citations
    assert "content" in citations

    assert citations["page_no"]>0
    assert len(citations["bboxes"])>0
    assert len(citations["bboxes"][0])==5
    assert len(citations["content"])>0
    assert citations["section_title"]==section_title
