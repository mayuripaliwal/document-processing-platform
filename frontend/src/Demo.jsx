import PDFViewer from "./PDFViewer";
import AskDocuments from "./AskDocuments";
import {useState} from "react";

export default function Demo(){
    const BACKEND_URL=import.meta.env.VITE_BACKEND_URL;
    const fileUrl="/QueryPDF_Sample_Document.pdf"
    const [pageNumber, setPageNumber]=useState(1);
    const [selectedBboxes, setSelectedBboxes] =useState([]);
    const searchUrl=`${BACKEND_URL}/demo/documents/search`;
    const [query, setQuery]=useState("");
    const exampleQuestions = [
        "Which smartphone supports wireless charging?",
        "Compare the battery capacities of all three models.",
        "Is accidental screen damage covered by warranty?",
        "Which model supports 3x optical zoom?"
    ];
    return (
        <div
        className="flex w-full min-w-0"
        >
            <div
            className="lg:px-10 md:px-5 px-1 min-w-0 flex-[2] overflow-auto"
            >
                <PDFViewer 
                file={fileUrl} 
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
            setPageNumber={setPageNumber}
            setSelectedBboxes={setSelectedBboxes}
            pageNumber={pageNumber}
            query={query}
            setQuery={setQuery}
            exampleQuestions={exampleQuestions}
            />
            </div>
        </div>
    )
}