import { DocumentTextIcon } from '@heroicons/react/24/outline';
import {useRef, useState} from "react";
import {formatFileSize} from "./Documents";
import {AUTH_STATUSES} from "./AuthConfig";
import axios from "axios";

export default function UploadDocument({setNewUpload, setAuthStatus}) {
    const BACKEND_URL=import.meta.env.VITE_BACKEND_URL;
    const fileInputRef = useRef(null);
    const MAX_FILE_SIZE_BYTES_PDF=10 * 1024 * 1024;

    const [fileUploadErrorMessage, setFileUploadErrorMessage]=useState("");

    const [uploadingDocument, setUploadingDocument]=useState(false);

    const [selectedFile, setSelectedFile]=useState(null);

    const [uploadProgress, setUploadProgress]=useState(0);

    async function handleSelectDocument(){
        fileInputRef.current?.click();
    }
    async function handleUploadDocument(){
        if (!selectedFile) {
            setFileUploadErrorMessage("No file chosen to upload.");
            return;
        }
        try{
            setUploadingDocument(true);
            setFileUploadErrorMessage("");
            setUploadProgress(0);
            const formData=new FormData();
            formData.append("file", selectedFile);

            const response=await axios.post(`${BACKEND_URL}/documents`,
                formData,
                {
                withCredentials:true,
                onUploadProgress:(progressEvent)=>{
                    if (progressEvent.total){
                        const percent=Math.round(
                            (progressEvent.loaded/progressEvent.total)*100
                        );
                        setUploadProgress(percent);
                    }
                }
            });
            if (response.status===201){
                setNewUpload(count=>count+1);
            }
        }
        catch(error){
            const status=error.response?.status;
            if (status===413){
                setFileUploadErrorMessage("Could not upload file. File size exceeds upload limit")
            }
            else if (status===422){
                setFileUploadErrorMessage("Could not upload file. File size exceeds maximum allowed pages.")
            }
            else if (status===415){
                setFileUploadErrorMessage("Could not upload file. File is not a valid PDF.")
            }
            else if (status===400){
                setFileUploadErrorMessage("Could not upload file. File name is not valid.")
            }
            else if (status===401){
                setFileUploadErrorMessage("Please login to continue.");
                setAuthStatus(AUTH_STATUSES.LOGGED_OUT);
            }
            else if (status===500){
                setFileUploadErrorMessage("Unable to upload file. Please try again.");
            }
            else if (status===429){
                setFileUploadErrorMessage("Daily file upload limit exceeded. Please try again when limit resets.")
            }
            else setFileUploadErrorMessage("Unable to connect to the server. Please try again.");
        }
        finally{
            setSelectedFile(null);
            setUploadingDocument(false);
            setUploadProgress(0);
        }
    }
  return (
    <>
    <div className="min-w-full px-4">
        <input
            ref={fileInputRef}
            type="file"
            accept=".pdf"
            hidden
            onChange={(event)=>{
                const file=event.target.files[0];

                if (!file){
                    return;
                }
                if (!file.name.toLowerCase().endsWith(".pdf")){
                    event.target.value="";
                    setSelectedFile(null);
                    setFileUploadErrorMessage("Please select a valid pdf file.");
                    return;
                }
                if (file.size > MAX_FILE_SIZE_BYTES_PDF){
                    event.target.value="";
                    setSelectedFile(null);
                    setFileUploadErrorMessage("File size must not exceed 10 MB.");
                    return;
                }
                setFileUploadErrorMessage("");
                setSelectedFile(file);
            }}
        />
        <button
        type="button"
        disabled={uploadingDocument}
        onClick={handleSelectDocument}
        className="relative block w-full rounded-lg border-2 border-dashed border-gray-300 p-10 text-center hover:border-indigo-400 focus:outline-2 focus:outline-offset-2 focus:outline-indigo-600"
        >
        <DocumentTextIcon
            aria-hidden="true"
            className="mx-auto size-12 text-indigo-500"
        />

        <span className="mt-2 block text-sm font-semibold text-gray-900">
            {selectedFile ? 
            <>
            <p>{`${selectedFile.name}`}</p>
            <p
            className="mt-1"
            >{`${formatFileSize(selectedFile.size)}`}</p> 
            </>: 
            "Upload a new document"}
        </span>
        </button>
        <button
        className="mt-4 relative block bg-indigo-500 text-gray-100 rounded-lg p-2 border-2 hover:bg-indigo-600 focus:outline-1 focus:outline-offset-1 focus:outline-indigo-600"
        disabled={uploadingDocument}
        onClick={handleUploadDocument}
        >
            Upload Document
        </button>
        {/**Upload progress bar */}
        {uploadingDocument && (
            <div className="mt-4 w-full">
                <div className="mb-1 flex justify-between text-sm">
                    <span className="text-gray-600">
                        Uploading document...
                    </span>
                    <span className="font-medium text-indigo-600">
                        {uploadProgress}%
                    </span>
                </div>

                <div className="h-2 w-full overflow-hidden rounded-full bg-gray-200">
                    <div
                        className="h-full rounded-full bg-indigo-500 transition-all duration-200"
                        style={{ width: `${uploadProgress}%` }}
                    />
                </div>
            </div>
        )}
    </div>
    <p
    className="py-2 text-red-600 text-sm"
    >
        {fileUploadErrorMessage}
    </p>
    </>
  );
}