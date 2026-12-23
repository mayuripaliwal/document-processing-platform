import tiktoken

TOKENIZER="o200k_harmony"

def estimate_tokens(text:str,tokenizer:str=TOKENIZER)->int:
    """- Uses `o200k_harmony` tokenizer when tokenizer not provided"""
    encoding=tiktoken.get_encoding(tokenizer)
    
    return len(encoding.encode(text))
