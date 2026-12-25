from abc import ABC, abstractmethod
from io import BytesIO
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

import pymupdf
from botocore.exceptions import ClientError
from fastapi import UploadFile

MAX_FILE_SIZE_BYTES=10485760
MAX_FILE_READ_BYTES=1048576

FILE_STORAGE_DIR=Path("uploads")

class FileTooLargeError(Exception):
    """
    File size exceeds maximum allowed size
    """
    pass
class InvalidFileNameError(Exception):
    """
    File does not have a valid file name
    """
    pass

class FilePageLimitExceeded(Exception):
    """
    - File exceeds allowed max page count
    """
    pass

class IFileStorage(ABC):
    """Abstract class for file storage.
    """
    def getMaxFileSize(self)->int:
        """
        Returns max file size that is permissible.
        """
        return MAX_FILE_SIZE_BYTES

    def isValidFileSize(self,file:UploadFile)->bool:
        """
        - Returns if a file has a permissible file size
        """
        return file.size is not None and file.size <= self.getMaxFileSize()

    def isValidFileType(self,file:UploadFile)->bool:
        """
        Returns if a file has a valid file type
        """
        return (
            file.filename is not None
            and file.content_type=="application/pdf"
        )
    
    @abstractmethod
    def save(self, file:BinaryIO, filename:str)->str:
        """- Stores a file and returns its storage key.
        - If filename is invalid , `InvalidFileNameError` is raised.
        """
        pass

    @abstractmethod
    def delete(self, storage_key:str)->None:
        """- Deletes a file using its storage_key.
        - If storage_key is invalid, `ValueError` is raised.
        """
        pass

    @abstractmethod
    def get(self, storage_key:str)->BytesIO | None:
        """- Returns file object.
        - If storage_key is invalid, raises Value Error
        - If not found, returns None
        """
        pass

class LocalStorage(IFileStorage):
    """
    - Stores file objects in local storage.
    """
    def __init__(self, upload_dir: Path):
        self.upload_dir=upload_dir.resolve()

    def save(self,file:BinaryIO, filename:str)->str:
        """
        - Saves a file locally and returns its storage key.
        - Also enforces file size check while reading, and raises ValueError when size exceeds
        maximum permissible file size
        """
        if not filename or Path(filename).name!=filename:
            raise InvalidFileNameError("Invalid filename")

        self.upload_dir.mkdir(parents=True,exist_ok=True)

        storage_key=f"{uuid4().hex}{Path(filename).suffix.lower()}"
        
        destination=self.upload_dir/storage_key

        try:
            file.seek(0)
            file_bytes_read=0

            with destination.open("xb") as output:
                while True:
                    chunk=file.read(MAX_FILE_READ_BYTES)
                    
                    if not chunk:
                        break

                    if len(chunk)+file_bytes_read>MAX_FILE_SIZE_BYTES:
                        raise FileTooLargeError("File exceeds maximum allowed size")
                    
                    file_bytes_read+=len(chunk)
                    output.write(chunk)

            return storage_key
        except Exception:
            #TODO: add logging later
            destination.unlink(missing_ok=True)
            raise
    
    def delete(self, storage_key:str)->None:
        """
        - Deletes a stored file using its storage key
        - If storage_key is invalid, raises Value Error
        - No exception is raised if file does not exist but storage_key is valid
        """

        if not storage_key or Path(storage_key).name!=storage_key:
            raise ValueError("Invalid storage key")

        destination=self.upload_dir/storage_key
        destination.unlink(missing_ok=True)

    def get(self, storage_key:str)->BytesIO | None:
        """- Returns BytesIO object from local storage for a given storage_key
        - If storage_key is invalid, raises Value Error
        - Returns None when not found
        """

        if not storage_key or Path(storage_key).name!=storage_key:
            raise ValueError("Invalid storage key")

        destination=self.upload_dir/storage_key

        if not destination.is_file():
            return None

        with destination.open("rb") as file:
            return BytesIO(file.read())

class ObjectStorage(IFileStorage):
    """
    - Stores file objects in supabase object storage.
    """
    def __init__(self, s3_client):
        self.s3_client=s3_client
        self._MAX_PAGE_COUNT=2

    def is_within_page_limit(self,file:BinaryIO)->bool:
        file_bytes=file.read()
        with pymupdf.open(stream=file_bytes, filetype="pdf") as doc:
            return len(doc)<=self._MAX_PAGE_COUNT

    def save(self,file:BinaryIO, filename:str)->str:
        """
        - Saves a file in object storage and returns its storage key.
        - Check file size does not exceed `MAX_FILE_SIZE_BYTES`
        """
        if not filename or Path(filename).name!=filename:
            raise InvalidFileNameError("Invalid filename")
        
        storage_key=f"{uuid4().hex}{Path(filename).suffix.lower()}"

        file.seek(0, 2) # move cursor to end of file

        file_size=file.tell() # get file size

        if file_size>self.getMaxFileSize():
            raise FileTooLargeError("File exceeds maximum allowed file size")

        file.seek(0)

        if not self.is_within_page_limit(file):
            raise FilePageLimitExceeded(f"File exceeds maximum pages allowed: {self._MAX_PAGE_COUNT}")

        file.seek(0) # move cursor to beginning of file

        self.s3_client.upload_fileobj(
            file,
            "documents",
            storage_key,
            ExtraArgs={
                "ContentType":"application/pdf"
            }
        )

        return storage_key
    
    def delete(self, storage_key:str)->None:
        """
        - Deletes a stored file using its storage key
        - If storage_key is invalid, raises Value Error
        - No exception is raised if file does not exist but storage_key is valid
        """

        if not storage_key or Path(storage_key).name!=storage_key:
            raise ValueError("Invalid storage key")

        self.s3_client.delete_object(
            Bucket="documents",
            Key=storage_key
        )


    def get(self, storage_key:str)->BytesIO | None:
        """- Returns BytesIO object from object storage for a given storage_key
        - If storage_key is invalid, raises Value Error
        - Returns None when file not found
        """
        if not storage_key or Path(storage_key).name!=storage_key:
            raise ValueError("Invalid storage key")
        
        try:
            response=self.s3_client.get_object(
                Bucket="documents",
                Key=storage_key
            )

            body=response["Body"]

            try:
                file_bytes=body.read()
            finally:
                body.close()

            return BytesIO(file_bytes)
        except ClientError as e:
            if e.response["Error"]["Code"]=="NoSuchKey":
                return None
            raise
        
    