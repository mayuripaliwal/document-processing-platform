import tiktoken

TOKENIZER="o200k_harmony"
encoding=tiktoken.get_encoding(TOKENIZER)

def estimate_tokens(text:str)->int:
    """- Uses `o200k_harmony` tokenizer."""
    
    return len(encoding.encode(text))
