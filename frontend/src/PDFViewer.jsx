import {useState, useEffect, useRef, useMemo} from "react";
import {Document, Page, pdfjs} from "react-pdf";
import "react-pdf/dist/Page/AnnotationLayer.css";
import "react-pdf/dist/Page/TextLayer.css";

pdfjs.GlobalWorkerOptions.workerSrc = new URL(
    'pdfjs-dist/build/pdf.worker.min.mjs',
    import.meta.url
).toString()

export default function PDFViewer({fileUrl, setPageNumber, pageNumber, selectedBboxes}){
    const [numPages, setNumPages]=useState(null);
    const [goToPage, setGoToPage]=useState(1);
    const [loadError, setLoadError]=useState("");

    const [pageRendered, setPageRendered]=useState(false);

    const pageRef=useRef(null);

    const file=useMemo(()=>({
        url:fileUrl,
        withCredentials:true
    }),[fileUrl]);

    const [containerWidth, setContainerWidth]=useState(0);

    const [originalPageWidth, setOriginalPageWidth]=useState(null);

    useEffect(()=>{
        setGoToPage(String(pageNumber))
    },[pageNumber]);

    useEffect(()=> {
        setPageRendered(false);
    },[pageNumber]);

    useEffect(()=>{
        const element=pageRef.current;
        if (!element) return;
        const observer=new ResizeObserver((entries)=>{
            const width=entries[0].contentRect.width;
            setContainerWidth(width);
        });

        observer.observe(element);

        return () => observer.disconnect();
    },[pageRendered]);

    return (
        <>
        <div 
        className="w-full min-w-0"
        >
            
            <Document
            file={file}
            onLoadSuccess={({numPages})=>setNumPages(numPages)}
            onLoadError={(error)=>{
                setLoadError(error.status);
            }}
            suspense={false}
            loading={
                <div className="mx-auto">
                    <p
                    className="text-center mt-4"
                    >
                        Loading document...
                    </p>
                </div>
            }
            error={
                <div className="mx-auto text-center mt-4">
                    {loadError===404 && "File not found."}
                    {loadError===500 && "Unable to retrieve the document."}
                    {loadError===401 && "Please log in to view this document."}
                </div>
            }
            >
                <div
                className="flex flex-wrap gap-2 items-center px-2 mb-2 mt-2 sm:gap-4 justify-center"
                >
                    <button
                    disabled={pageNumber<=1}
                    onClick={()=>setPageNumber(p=>p-1)}
                    >
                        Previous
                    </button>
                    <form
                    className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 shadow-sm"
                    onSubmit={(event)=>{
                        event.preventDefault();
                        const requestedPage=Number(goToPage);
                        if (Number.isInteger(requestedPage) && requestedPage>=1 && requestedPage<=numPages){
                            setPageNumber(requestedPage);
                        }
                    }}
                    >
                        <input
                            id="go-to-page"
                            type="number"
                            min="1"
                            max={numPages ?? 1}
                            step="1"
                            required
                            value={goToPage}
                            onChange={(event)=>setGoToPage(event.target.value)}
                            disabled={!numPages}
                            className="w-6 sm:w-12 rounded-md border border-slate-200 px-2 py-1 text-center text-sm font-medium outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100 disabled:opacity-50"
                        />
                    </form>
                    <button
                    disabled={pageNumber>=numPages}
                    onClick={()=>setPageNumber(p=>p+1)}
                    >
                        Next
                    </button>
                </div>
                <div
                className="relative mx-auto  w-full max-w-[900px] min-w-0"
                ref={pageRef}
                >
                    <Page 
                    pageNumber={pageNumber}
                    onRenderSuccess={()=>setPageRendered(true)}
                    width={containerWidth>0?containerWidth:undefined}
                    onLoadSuccess={(pdfPage)=>{
                        setOriginalPageWidth(pdfPage.originalWidth);
                    }}
                    ></Page>
                    {pageRendered && containerWidth>0 && originalPageWidth &&  selectedBboxes.map((bbox, index)=>{
                        
                        const [page, x0, y0, x1, y1] = bbox;
                        if (page!==pageNumber) return;

                        const scale=containerWidth/originalPageWidth;
                        const top=y0*scale;
                        const left=x0*scale;
                        const height=(y1-y0)*scale;
                        const width=(x1-x0)*scale;
                        return (
                            <div
                            key={index}
                            className="absolute bg-yellow-300/40 pointer-events-none"
                            style={{
                                top:`${top}px`,
                                left:`${left}px`,
                                width:`${width}px`,
                                height:`${height}px`
                            }}
                            >
                            </div>
                        );                        
                    })}
                    
                </div>
                
            </Document>
        </div>
        </>
    )
}