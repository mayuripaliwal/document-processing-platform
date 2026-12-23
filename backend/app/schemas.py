from pydantic import BaseModel, EmailStr, Field


class UserAccount(BaseModel):
    """
    A valid user account model with valid email and minimum 8 char length password
    """
    email:EmailStr
    password:str=Field(min_length=8)

class SearchQuery(BaseModel):
    """
    A valid search query with char length limits
    """
    query:str=Field(min_length=1, max_length=200)

class AnswerPart(BaseModel):
    """
    A valid answer part with its citations.
    """
    text:str
    citations:list[int]

class AnswerResponse(BaseModel):
    """
    Answer response comprising of answer parts
    """
    answer_parts:list[AnswerPart]