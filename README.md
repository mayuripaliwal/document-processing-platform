# QueryPDF - Document Processing Platform
[![CI](https://github.com/mayuripaliwal/document-processing-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/mayuripaliwal/document-processing-platform/actions/workflows/ci.yml)
[![codecov](https://codecov.io/gh/mayuripaliwal/document-processing-platform/branch/main/graph/badge.svg)](https://codecov.io/gh/mayuripaliwal/document-processing-platform)
![GitHub License](https://img.shields.io/github/license/mayuripaliwal/document-processing-platform)

QueryPDF lets you upload PDF documents and provides AI-powered answers to your questions with chunk-level citations. Clicking a citation navigates to the page on which the source is present and highlights the cited text in the original PDF, making it easy to verify the information.

## Link
[Try Query PDF](https://querypdf.vercel.app/)

## Demo

https://github.com/user-attachments/assets/79f31021-8881-4ed0-9b6a-46684e18ede0

### 1. Ask Documents
<img src="frontend/public/Ask_Documents_Screenshot.png" width="700"/>

### 2. My Documents
<img src="frontend/public/My_Documents_Demo_Screenshot.png" width="700"/>

## Run with Docker

1. Make sure [Docker Desktop](https://www.docker.com/products/docker-desktop/) is **installed and running**.

2. Clone the repository:

    ```bash
    git clone https://github.com/mayuripaliwal/document-processing-platform.git
    cd document-processing-platform
    ```

3. Environment setup prerequisites:
- A Groq API key for AI-powered features.
- Supabase Credentials in /backend/.env are optional, so skip them when ENVIRONMENT is set to development (which is the set default in .env.example)
- Create .env file in /backend (It can be copied from /backend/.env.example)
- Replace the placeholders for these variables in .env file:
    - JWT_SECRET_KEY:
        - Generate using this command:
        ```bash
        python3 -c "import secrets; print(secrets.token_hex(32))"
        ```

    - GROQ_API_KEY:
        - Get Groq API key from: https://console.groq.com/keys

4. Start the application:

    ```bash
    docker compose up --build -d
    ```

    - The backend automatically enables the pgvector extension and applies Alembic database migrations before starting the API server.

    - The frontend waits for the backend health check to pass before starting.

5. Once the containers are running, open the frontend at:

    ```text
    http://localhost:5173
    ```

6. API docs can be viewed at:

    ```text
    http://localhost:8000/docs
    ```

7. Docker Compose starts the complete application stack:

* React + Vite frontend
* FastAPI backend
* PostgreSQL database 
* Redis
* ARQ background worker

8. To stop the application:

    ```bash
    docker compose down
    ```

9. To erase database and document file volumes

    ```bash
    docker compose down -v
    ```

## Architecture Diagram - Document Processing

```mermaid
flowchart LR
    FE[Frontend<br/>React]
    BE[Backend<br/>FastAPI]
    U([User])
    W[Background Worker<br/>ARQ]

    subgraph R[Redis]
    Q[Arq Job Queue]
    PS[Pub/Sub Channels]
    end

    FS[(File Storage)]
    U <--> FE
    FE <-->|HTTP Requests/Responses| BE
    BE-->|SSE document_status updates|FE

    BE --> |Store document metadata|DB[(PostgreSQL<br/>Database)]
    BE -->|Store uploaded document| FS

    BE -->|Enqueue process_document|Q
    BE-->|Subscribe to document_status events|PS
    W-->|Publish document_status events|PS
    Q-->|Consume job process_document|W

    W -->|Store chunks, embeddings and metadata| DB
    FS --> |Retrieve uploaded document|W
```

## Tech Stack

|Category|Tools Used|
|---|---|
|Frontend| React, React Router, JavaScript, Tailwind CSS, React PDF|
|Backend| Python, FastAPI|
|Database and ORM| PostgreSQL, SQLAlchemy, Alembic|
|Vector Search| pgvector extension |
|Document Storage|Supabase Storage (S3-compatible API) + boto3 |
|Document Processing (Text and meta data extraction)| `pymupdf`|
|Text Chunking| Layout-based chunking (pymupdf `to_chunks`)|
|Embedding Model| Sentence Transformers (`all-MiniLM-L6-v2`)|
|LLM Integration| Groq API|
|Background Job Processing| ARQ|
|Job queue & Pub/Sub| Redis|
|Authentication| JWT, Argon2|
|Testing| pytest|
|Deployment|Frontend-Vercel, Backend and Worker-Render, Database-Neon, Object Storage-Supabase, Redis-Upstash|

> Note: Document Storage supports both `ObjectStorage` as well as `LocalStorage` through the `IFileStorage` abstraction. Currently, `ObjectStorage` is used, implemented using boto3 and Supabase storage's S3 compatible API. `LocalStorage` is kept as an option for local testing.

## Features
- Upload, view and delete PDF Documents.
- Track document processing through `UPLOADED`, `PROCESSING`, `COMPLETED`, and `FAILED` states.
- Ask questions about PDF documents using AI-powered question-answering.
- Get answers with validated source citations and navigate directly to the corresponding pages in the PDF viewer.
- Click on a citation to highlight it in the PDF viewer

> Note: Citation validation ensures that citations returned by the LLM correspond to chunks actually retrieved from the document. It does not guarantee that those chunks directly support the generated answer.

## Design Decisions

### Chunk-level citations and PDF Highlighting
- Used layout-aware chunking strategy instead of recursive character text splitting to preserve bounding-box coordinates.
- Stored bbox coordinates, page number and section title for each chunk.
- To ensure highlight overlay maps directly on to the chunk text, I used a resize observer on the rendered PDF page to scale the overlay coordinates based on its width, keeping highlight overlays accurately aligned with the cited text across different screen sizes.

### IFileStorage abstraction
- Designed a file storage abstraction to switch between LocalStorage and ObjectStorage based on environment(development/production).
- This abstraction makes it easy to test the code without adding ObjectStorage client in tests, as well as easier to extend to other file storage implementations.

### Asynchronous document processing
- Used ARQ with Redis to enqueue document processing jobs and execute them separately in a worker process.
- Used SSE instead of polling in frontend to get near real-time document_status updates as the worker processes the job.
- Used Redis Pub/Sub to connect document_status event in worker to the backend.

### Hybrid Retrieval with Reciprocal Rank Fusion(RRF)
- Implemented a hybrid search strategy combining cosine similarity(pgvector) using embeddings and exact keyword match, and generated final ranks using RRF to retrieve top 10 chunks.

## API Endpoints

|Method|Route|Authentication|Description|
|---|---|---|---|
|`GET`|`/auth`|No|Checks if user is logged in or not|
|`POST`|`/signup`|No| Creates a new user account|
|`POST`|`/login`|No|Authenticate a user and set httponly cookie `access_token` for access to protected endpoints|
|`POST`|`/logout`|No|Log out the user by clearing `access_token` cookie|
|`POST`|`/documents`|Yes|Uploads a document for a user|
|`GET`|`/documents`|Yes|Fetches all documents for a given user|
|`DELETE`|`/documents/{document_id}`|Yes| Deletes the document with the given `document_id`|
|`POST`|`/documents/{document_id}/search`|Yes|Returns answer and its sources for a user query for a given `document_id`|
|`GET`|`/documents/{document_id}/file`|Yes|Returns document object for a given `document_id` using a streaming response|
|`GET`|`/documents/status`|Yes|Returns document_status updates for the authenticated `user_id` using streaming response|


## Database Schema

The application uses 3 tables:

### 1. `users`

- This table stores user related data with the following fields:

|Column|Type|Constraints|Description|
|---|---|---|---|
|id|BigInteger|PRIMARY KEY|Unique identifier for a user record|
|email|String(255)|UNIQUE, NOT NULL|Email address of the user created on sign up|
|password_hash|String(255)|NOT NULL|Password hash created of the user password using argon2-cffi|
|created_at|DateTime|NOT NULL|Timezone-aware timestamp of user account creation|

### 2. `documents`

- This table stores all the uploaded documents with following fields:

|Column|Type|Constraints|Description|
|---|---|---|---|
|id|BigInteger|PRIMARY KEY|Unique identifier for documents|
|user_id | BigInteger | FOREIGN KEY, NOT NULL | References the user_id of the user to whom the document belongs to|
|file_name | String(255) | NOT NULL | The file name of the file uploaded by the user|
|stored_file_name | String(255) | UNIQUE, NOT NULL | Unique `storage_key` generated using uuid4 to prevent file name collisions|
|mime_type|String(100)|NOT NULL|File type (eg: application/pdf)|
|file_size|BigInteger|NOT NULL|File size of the document in bytes|
|created_at|DateTime|NOT NULL, DEFAULT NOW()|Timezone-aware timestamp when document is uploaded|
|document_status|Enum(DocumentStatus)|NOT NULL|Status of the document in the document processing pipeline|

> - `user_id` is a foreign key referencing `users.id`.
> - When a user record is deleted, all the documents referencing that `user_id` are deleted as well (ON DELETE CASCADE).

#### `document_status` 

- Defines 4 valid states for a document.

|State|Description|
|---|---|
|UPLOADED|The document is successfully uploaded in storage (as a file) as well as in database (as a record)|
|PROCESSING|The document is in one of these stages - (Text Extraction, Chunking, or Embedding Generation)|
|COMPLETED|The document's text extraction, chunking and embedding generation are completed.|
|FAILED|Failed to process document at either of these stages - (Text Extraction, Chunking, or Embedding Generation)|


### 3. `document_chunks`

- This table stores the extracted text and meta data for each chunk of the document's text

|Column|Type|Constraints|Description|
|---|---|---|---|
|id|BigInteger|PRIMARY KEY|Unique identifier for each chunk|
|document_id|BigInteger|FOREIGN KEY, NOT NULL|Refers to document id of the document to which a chunk belongs to|
|chunk_index|Integer|NOT NULL|Index of the chunk relative to a document|
|content|Text|NOT NULL|Extracted text of the chunk|
|embedding|Vector(384)|---|Vector embedding of the extracted text|
|page_no|Integer|NOT NULL|Page number on which the chunk exists in the document|
|section_title|Text|---|Section title of the chunk|
|bboxes|JSONB|NOT NULL|Stores bounding box coordinates of the chunk for locating chunk text in the PDF viewer|

> - `document_id` is a foreign key referencing `documents.id`.
> - When a document record is deleted, all the chunks referencing that `document_id` are deleted as well (ON DELETE CASCADE).
> - UNIQUE(`document_id`, `chunk_index`) constraint exists to prevent duplicate insertion of the same chunk in the table.
