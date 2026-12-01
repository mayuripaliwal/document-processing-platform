import {useEffect, useState, useCallback} from 'react';
import {AUTH_STATUSES} from "./AuthConfig";
import UploadDocument from "./UploadDocument";
import {TrashIcon} from '@heroicons/react/24/outline';
import PDFViewer from "./PDFViewer";
import {Link} from "react-router-dom";

export function formatFileSize(file_size_bytes){
    if (file_size_bytes>=1024*1024){
        return `${(file_size_bytes / (1024*1024)).toFixed(2)} MB`;
    }
    if (file_size_bytes>=1024){
        return `${(file_size_bytes / (1024)).toFixed(2)} KB`;
    }
    return `${file_size_bytes} B`;
}
export default function Documents({setAuthStatus}){
    const BACKEND_URL=import.meta.env.VITE_BACKEND_URL;
    const [documents, setDocuments] =useState([]);

    const [newUpload, setNewUpload]=useState(0);

    const [loadingDocuments, setLoadingDocuments]=useState(false);

    const [getUserDocumentsError, setGetDocumentsError]=useState("");

    const [deleteDocumentsError, setDeleteDocumentsError]=useState("");

    const [offset, setOffset] = useState(0);

    const [total, setTotal] = useState(0);

    const [hasMore, setHasMore] = useState(false);

    const PAGE_SIZE = 10;


    function formatDate(given_date){
        const date=new Date(given_date);
        return date.toLocaleDateString();
    }

    async function getUserDocuments(){
        setGetDocumentsError("");
        setDeleteDocumentsError("");
        setLoadingDocuments(true);
        try{
            const response=await fetch(`${BACKEND_URL}/documents?limit=${PAGE_SIZE}&offset=${offset}`,{
                method:"GET",
                credentials:"include",
                headers:{
                    "Content-Type":"application/json"
                }
            });

            if (!response.ok){
                if (response.status===401){
                    setAuthStatus(AUTH_STATUSES.LOGGED_OUT);
                }
                else {
                    setGetDocumentsError("Something went wrong. Please try again.");
                }
                return null;
            }
            else{
                const result=await response.json();
                setDocuments(prevDocuments=>result["documents"].map(newDocument => {
                    const existingDocument = prevDocuments.find(
                        doc => doc.id === newDocument.id
                    );

                    return existingDocument?.document_status === "PROCESSING"
                        ? { ...newDocument, message: existingDocument.message }
                        : newDocument;
                }));
                setTotal(result["total"]);
                setHasMore(result["hasMore"]);
                return result["documents"];
            }
        }
        catch(error){
            setGetDocumentsError("Unable to connect to the server. Please try again.");
            return null;
        }
        finally{
            setLoadingDocuments(false);
        }
    }

    {/**This use effect is for updating documents whenever a new document is uploaded 
    or when fetching next page  */}
    useEffect(()=>{
        getUserDocuments()
    },[newUpload, offset])

    {/**Server sent events for document status */}
    useEffect(()=>{
        const eventSource=new EventSource(
            `${BACKEND_URL}/documents/status`,
            {
                withCredentials:true
            }
        )
    
        eventSource.onmessage=(event)=>{
            const data=JSON.parse(event.data);
            setDocuments(prevDocuments=>prevDocuments.map(document=>document.id===data.document_id?{...document, ...data}:document))
        }

        eventSource.onerror=(error)=>{
            console.log(error);
        }

        return () => {
            eventSource.close();
        }
    },[BACKEND_URL]);

    async function handleDeleteDocument(documentId) {
        setDeleteDocumentsError("");
        try {
            const response = await fetch(`${BACKEND_URL}/documents/${documentId}`,{
                method: "DELETE",
                credentials: "include",
            });

            if (!response.ok) {
                if (response.status===401){
                    setAuthStatus(AUTH_STATUSES.LOGGED_OUT);
                }
                else {
                    setDeleteDocumentsError("Unable to delete document. Please try again.");
                }
            }
            else{
                await getUserDocuments();
            }
        } catch (error) {
            setDeleteDocumentsError("Unable to connect to the server. Please try again.")
        }
    }

    const statusColors={
        UPLOADED:"ring-1 ring-inset text-amber-600 ring-amber-200",
        PROCESSING:"ring-1 ring-inset text-blue-600 ring-blue-200",
        COMPLETED:"ring-1 ring-inset text-green-600 ring-green-200",
        FAILED:"ring-1 ring-inset text-red-600 ring-red-200"
    }
    const stageProgress = {
        CHUNKING: 0,
        GENERATING_EMBEDDINGS: 50,
        SAVING_CHUNKS: 99
    };
    const statusMessage={
        UPLOADED:"File uploaded",
        PROCESSING:"Processing",
        COMPLETED:"Ready",
        FAILED:"Failed to process file"
    };
    const stageMessage={
        CHUNKING:`Splitting document into chunks`,
        GENERATING_EMBEDDINGS: "Generating embeddings...",
        SAVING_CHUNKS:"Storing chunks and embeddings...",
    }
    const stageNumber = {
        CHUNKING: "1/3",
        GENERATING_EMBEDDINGS: "2/3",
        SAVING_CHUNKS: "3/3"
    };

    return (
        <div
        className="flex-col w-full  overflow-x-auto"
        >
        {getUserDocumentsError && documents.length===0 && !loadingDocuments &&(
            <p
            className="mt-4 text-center text-lg text-red-600"
            >
                {getUserDocumentsError}
            </p>
        )}
        <div className="mt-10 min-h-full flex-col justify-center items-start ">
            <UploadDocument setNewUpload={setNewUpload} setAuthStatus={setAuthStatus}></UploadDocument>
        {documents.length===0 && !loadingDocuments && !getUserDocumentsError && (
            <p
            className="mt-4 text-center text-xl text-gray-600"
            >
                Nothing to show here.
            </p>
        )
        }
        {deleteDocumentsError  && !loadingDocuments &&(
            <p
            className="mt-4 text-center text-lg text-red-600"
            >
                {deleteDocumentsError}
            </p>
        )}
        {documents.length>0 && (
            
            <div
            className=""
            >
            <ul
            className="mx-auto grid w-full max-w-6xl grid-cols-1 gap-4"
            >
            {/**Documents table data */}
            {documents.map((document)=>{
                const progress = stageProgress[document.message] ?? 0;
                return (
                <li 
                key={document.id}
                className="flex flex-col justify-between gap-4 rounded-xl border border-gray-200 bg-white px-5 py-3 shadow-sm transition hover:shadow-md"
                >
                    <div
                    className="flex justify-between gap-3 items-start"
                    >
                        <Link
                        to={`/documents/${document.id}`}
                        className="truncate font-medium text-gray-600"
                        >
                            {document.file_name}
                        </Link>
                        <span
                        className={`w-fit shrink-0 rounded-full px-3 py-1 text-xs ${statusColors[document.document_status]||"text-gray-600 bg-gray-100"}`}
                        >   
                            {statusMessage[document.document_status]}
                        </span>
                    </div>
                    {/**Document status message */}
                    {document.document_status==="PROCESSING" && document.message &&(
                        <p
                        className="text-sm text-blue-600"
                        >
                            Step {stageNumber[document.message]} · {stageMessage[document.message]}
                        </p>
                    )}
                    {document.document_status === "PROCESSING" && (
                    <div className="space-y-2">
                        <div className="h-2 w-full rounded-full bg-blue-100 overflow-hidden">
                            <div
                                className="h-full rounded-full bg-blue-600 transition-all duration-900"
                                style={{ width: `${progress}%` }}
                            />
                        </div>
                    </div>
                    )}
                    <div
                    className="flex items-center justify-between gap-2 border-t border-gray-100 pt-3"
                    >
                    <div
                    className="flex items-center gap-4 text-sm text-gray-500"
                    >
                        <span
                        className="text-sm text-gray-600"
                        >   
                            {formatDate(document.created_at)}
                        </span>
                        <span
                        className="text-sm text-gray-600"
                        >
                            {formatFileSize(document.file_size_bytes)}
                        </span>
                    </div>
                    {/**Delete icon */}
                    <button
                    onClick={()=>handleDeleteDocument(document.id)}
                    >
                        <TrashIcon
                        className="w-6 h-6 text-red-600"
                        />
                    </button>
                    </div>
                </li>

            )})}
            </ul>
            <div className="mt-6 flex items-center justify-center gap-4">
                <button
                    disabled={offset === 0 || loadingDocuments}
                    onClick={() => setOffset(offset - PAGE_SIZE)}
                    className="text-sm text-blue-600 disabled:text-gray-400 hover:text-blue-800 hover:bg-blue-100 disabled:hover:bg-transparent rounded-lg p-1"
                >
                    ← Previous
                </button>

                <span className="text-sm text-gray-600">
                    Page {1+(offset / PAGE_SIZE)} of {Math.ceil(total / PAGE_SIZE)}
                </span>

                <button
                    disabled={!hasMore || loadingDocuments}
                    onClick={() => setOffset(offset + PAGE_SIZE)}
                    className="text-sm text-blue-600 disabled:text-gray-400 hover:text-blue-800 hover:bg-blue-100 disabled:hover:bg-transparent rounded-lg p-1"
                >
                    Next →
                </button>
            </div>

            </div>
                
    )
        }
        </div>
        </div>
    )
}