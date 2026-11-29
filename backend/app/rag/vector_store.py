# Supabase Client and pgvector Engine

# what it does: Connects to supabase storage, the doc_summaries table, and initializes our pgvector store backed by text embedding model

from functools import lru_cache
from supabase import create_client, Client
from langchain_huggingface import HuggingFaceEmbeddings, HuggingFaceEndpointEmbeddings
from langchain_postgres import PGVector
from sqlalchemy import Engine, create_engine
from app.core.config import get_settings

settings = get_settings()

COLLECTION_NAME = 'anchordocs_chunks'


def _database_url() -> str:
    db_url = settings.SUPABASE_DB_URL
    if db_url.startswith('postgresql://'):
        return db_url.replace('postgresql://', 'postgresql+psycopg://', 1)
    return db_url

@lru_cache
def get_supabase_client() -> Client:
    """Client for supabase storage (raw PDFs, DOCs) and doc_summarizes metadata"""
    return create_client(settings.SUPABASE_URL,  settings.SUPABASE_SECRET_KEY)



@lru_cache
def get_embeddings_model():
    """
    Return the configured embedding provider.

    Hosted Hugging Face inference is the production default: it avoids loading
    a large local PyTorch model in the API process, which can exhaust a small
    web instance during an upload or retrieval request. It uses the same MiniLM
    model as the original local implementation, so existing vectors remain
    compatible.
    """
    provider = settings.EMBEDDING_PROVIDER.lower()
    if provider == 'huggingface':
        if not settings.HUGGINGFACE_API_KEY:
            raise ValueError(
                "HUGGINGFACE_API_KEY is required when EMBEDDING_PROVIDER is 'huggingface'."
            )
        return HuggingFaceEndpointEmbeddings(
            model='sentence-transformers/all-MiniLM-L6-v2',
            task='feature-extraction',
            huggingfacehub_api_token=settings.HUGGINGFACE_API_KEY,
        )

    if provider != 'huggingface-local':
        raise ValueError(
            "EMBEDDING_PROVIDER must be either 'huggingface' or 'huggingface-local'."
        )

    return HuggingFaceEmbeddings(
        model_name="sentence-transformers/all-MiniLM-L6-v2",
        # Change to "cuda" if you have an NVIDIA GPU
        model_kwargs={"device": "cpu"}
    )


@lru_cache
def get_vector_database_engine() -> Engine:
    """Database engine for vector maintenance that does not load embeddings."""
    return create_engine(
        _database_url(),
        pool_pre_ping=True,
        pool_size=2,
        max_overflow=0,
        connect_args={'connect_timeout': 10},
    )

@lru_cache
def get_vector_store() -> PGVector:
    """
    connects to supabase postgres + pgvector.
    Automatically creates the vector collection table on first run
    """

    return PGVector(
        collection_name=COLLECTION_NAME,
        embeddings=get_embeddings_model(),
        use_jsonb=True,
        connection=_database_url(),
    )
