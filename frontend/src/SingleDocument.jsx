import {useParams} from "react-router-dom";
import {useState, useMemo} from "react";
import PDFViewer from "./PDFViewer";
import AskDocuments from "./AskDocuments";

export default function SingleDocument({setAuthStatus}){
    const {documentId}=useParams();
    const BACKEND_URL=import.meta.env.VITE_BACKEND_URL;
    const fileUrl=`${BACKEND_URL}/documents/${documentId}/file`;
    const searchUrl=`${BACKEND_URL}/documents/${documentId}/search`
    const file=useMemo(()=>({
            url:fileUrl,
            withCredentials:true
    }),[fileUrl]);
    const [pageNumber, setPageNumber]=useState(1);
    const [selectedBboxes, setSelectedBboxes] =useState([]);
    const [query, setQuery]=useState("");
    return (
        <div
        className="flex w-full min-w-0"
        >
            <div
            className="min-w-0 flex-[2] overflow-auto"
            >
                <PDFViewer 
                file={file} 
                pageNumber={pageNumber} 
                setPageNumber={setPageNumber}
                selectedBboxes={selectedBboxes}
                />
            </div>
            <div
            className="min-w-0 flex-[2]"
            >
            <AskDocuments 
            searchUrl={searchUrl}
            setAuthStatus={setAuthStatus} 
            setPageNumber={setPageNumber}
            setSelectedBboxes={setSelectedBboxes}
            pageNumber={pageNumber}
            query={query}
            setQuery={setQuery}
            />
            </div>
        </div>
    )
}