import {AUTH_STATUSES} from "./AuthConfig";
import {useState} from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from 'remark-gfm';
import removeMarkdown from 'remove-markdown';

export default function AskDocuments({setAuthStatus, setPageNumber, setSelectedBboxes, pageNumber, searchUrl, query, setQuery, exampleQuestions}){
    const BACKEND_URL=import.meta.env.VITE_BACKEND_URL;
    const MAX_QUERY_LENGTH = 200;
    
    const [loading, setLoading]=useState(false);

    const [answer, setAnswer] = useState(null);

    const [searchError, setSearchError]=useState("");

    async function handleSearch(event){
        event.preventDefault();
        setLoading(true);
        const payload={query:query};
        try {
            const response = await fetch(searchUrl,{
                method:"POST",
                credentials:"include",
                headers:{
                    "Content-Type":"application/json"
                },
                body:JSON.stringify(payload)
            });

            if (!response.ok){
                if (response.status===401){
                    setAuthStatus(AUTH_STATUSES.LOGGED_OUT);
                    setAnswer(null);
                }
                else if (response.status===503){
                    setSearchError("Ask Documents is unavailable at the moment. Please try again later.")
                    setAnswer(null);
                }
                else if (response.status===404){
                    setSearchError("We could not find what you were looking for.");
                    setAnswer(null);
                }
                else if (response.status===429){
                    setSearchError("Rate limit exceeded. Please try again after usage limit resets.");
                    setAnswer(null);
                }
                else{
                    setSearchError("Something went wrong. Please try again.")
                    setAnswer(null);
                }
            }
            else{
                const result= await response.json();
                setAnswer(result);
                setSearchError("");
            }
        }
        catch(error){
            setSearchError("Unable to connect to the server. Please try again.");
            setAnswer(null);
        }
        finally{
            setLoading(false);
        }
    }

    function handleClickCitation(page_no, bboxes){
        if (pageNumber!==page_no) setPageNumber(Number(page_no));
        setSelectedBboxes(bboxes);
    }
    return (
        <main
        className="w-full max-w-4xl px-4 sm:px-6 mx-auto"
        >
        <header className="mb-8 text-center">

            <h1 className="mt-4 text-2xl sm:text-3xl font-bold tracking-tight text-gray-900">
                Ask this document
            </h1>

            <p className="mt-3 text-sm sm:text-base text-gray-500">
                Find answers from this document using AI.
            </p>
            <div className="mt-2 flex flex-wrap gap-2">
                {exampleQuestions && exampleQuestions.map((question, index) => (
                    <button
                        key={index}
                        onClick={() => setQuery(question)}
                        className="text-sm px-3 py-2 rounded-lg
                                border border-slate-200
                                hover:bg-blue-50 hover:border-blue-300
                                transition-colors text-left"
                    >
                        {question}
                    </button>
                ))}
            </div>
        </header>
        {/* Search form */}
        <form
            onSubmit={handleSearch}
            className="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm"
        >
            <textarea
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Ask a question about your documents..."
                maxLength={MAX_QUERY_LENGTH}
                rows={3}
                className="w-full resize-y border-0 bg-transparent p-2 text-gray-800 outline-none placeholder:text-gray-400 focus:ring-0"
            />

            <div className="flex flex-wrap gap-3 items-center justify-between border-t border-gray-100 pt-3">
                <span className="text-xs text-gray-400">
                    {query.length}/{MAX_QUERY_LENGTH} characters
                </span>

                <button
                    type="submit"
                    disabled={loading || !query.trim()}
                    className="rounded-xl bg-blue-600 px-5 py-2.5 text-sm font-medium text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
                >
                    {loading ? "Searching..." : "Search →"}
                </button>
            </div>
        </form>
        {searchError && !loading && (
            <p
            className="mt-4 text-red-600 text-center text-sm"
            >
                {searchError}
            </p>
        )}
        {/* Answer */}
            {!loading && answer && answer.length>0 && (
                <section className="mt-8 mb-8">
                    <div className="rounded-2xl border border-gray-200 bg-white p-4 sm:p-6 shadow-sm">
                        <div className="mb-4 flex items-center gap-2">
                            <span className="text-xl text-blue-600">✦</span>
                            <h2 className="text-lg font-semibold text-gray-900">
                                Answer
                            </h2>
                        </div>

                        <div
                        className="prose prose-gray max-w-none leading-7"
                        >  
                            {answer.map((part, index)=>(
                                <div key={index}>
                                <ReactMarkdown
                                remarkPlugins={[remarkGfm]}
                                >
                                    {part.answer_part}
                                </ReactMarkdown>
                                
                                {part.citations.length>0 &&(
                                    <div className="mt-3 flex flex-col gap-2">
                                        {part.citations.map(({page_no, section_title, bboxes, content}, index)=>{
                                            const preview=removeMarkdown(content);
                                            return (
                                                <button
                                                type="button"
                                                key={index}
                                                onClick={()=>handleClickCitation(page_no,bboxes)}
                                                className="block w-full max-w-full text-left break-words text-sm rounded-lg bg-blue-100 p-1 hover:bg-blue-200"
                                                >
                                                    <p
                                                    className="font-semibold text-left m-2"
                                                    >
                                                        Page: {page_no} ⋅ {removeMarkdown(section_title)}
                                                    </p>
                                                    <p
                                                    className="text-sm text-gray-500 text-left m-2"
                                                    >
                                                        {preview.length>100?preview.slice(0, 100)+"...":preview}
                                                    </p>
                                                
                                                </button>
                                            )
                                            })}
                                    </div>
                                )}
                                </div>
                            ))}                             
                               
                        </div>
                    </div>
                </section>
            )}
        </main>
    )
}
