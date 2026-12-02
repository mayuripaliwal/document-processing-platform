from fastembed import TextEmbedding

def load_embedding_model():
    """
    Loads the embedding model for vector search
    """
    model=TextEmbedding(
        model_name="snowflake/snowflake-arctic-embed-xs",
        threads=1
        )
    return model