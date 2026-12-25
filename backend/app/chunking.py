from abc import ABC, abstractmethod
from typing import BinaryIO

import pymupdf


class IChunking(ABC):
    """
    - Chunking Interface
    """
    @abstractmethod
    def extract_chunks(self,file:BinaryIO)->list[str]:
        """
        Returns chunks of max_size=400 from given file
        """
        pass

class LocalChunking(IChunking):
    """- Generates chunks locally using pymupdf
    """
    def __init__(self,estimate_tokens):
        self._estimate_tokens=estimate_tokens

    def extract_chunks(self,file:BinaryIO)->list[str]:
        """
        - Extracts chunks from given file
        - Each chunk contains atmost 400 tokens using provided `estimate_tokens` function.
        """
        MAX_TOKENS_PER_CHUNK=400
        file.seek(0)

        with pymupdf.open(stream=file, filetype="pdf") as pdf:
            
            chunks=pdf.to_chunks(
                max_tokens=MAX_TOKENS_PER_CHUNK,
                tokenizer=self._estimate_tokens
            )

        return chunks

    