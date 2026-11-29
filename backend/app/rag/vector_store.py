# Supabase Client and pgvector Engine

# what it does: Connects to supabase storage, the doc_summaries table, and initializes our pgvector store backed by text embedding model

from functools import lru_cache
from supabase import create_client, Client
from langchain_postgres import PGVector
from sqlalchemy import Engine, create_engine
from app.core.config import get_settings
from app.rag.demo_embeddings import DemoEmbeddings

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

    The demo uses a small deterministic local embedding, which avoids model
    downloads and paid hosted-inference credits on Render.
    """
    provider = settings.EMBEDDING_PROVIDER.lower()
    if provider == 'demo-local':
        return DemoEmbeddings()

    raise ValueError("EMBEDDING_PROVIDER must be 'demo-local' for this demo deployment.")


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
