# Multi-Tenant Vector + Vectorless Retrieval

# what it does:
# retrieve_vector_chunks(query, workspace_id, k=5): Runs similarity search with scores in pgvector, strictly filtered by workspace_id so workspace are isolated, and returns formatted chunks with their chunk_id and similarity score

# retrieve_vectorless_summaries(workspace_id): fetch all document-level summaries for that workspace directly from postgres-ideal when a user asks, "what documents are in my workspace" or "give me an overview of the architecture spec" without relying on fragile vector similarity


from sqlalchemy import text

from app.rag.vector_store import (
    get_supabase_client,
    get_vector_database_engine,
    get_vector_store,
)


def _active_document_ids(workspace_id: str) -> list[str]:
    """Return only documents that still exist in the workspace metadata table.

    Vector rows can outlive a failed or interrupted delete operation. Restricting
    retrieval to the active document ids prevents those orphaned rows from ever
    being used as answer context.
    """
    response = (
        get_supabase_client()
        .table('doc_summaries')
        .select('doc_id')
        .eq('workspace_id', workspace_id)
        .execute()
    )
    return [document['doc_id'] for document in (response.data or [])]


def retrieve_vector_chunks(
        query: str,
        workspace_id: str,
        k: int = 5
) -> list[dict]:
    """
    Retrieve top-k semantically similar chunks strictly scoped to 'workspace_id'
    """

    active_doc_ids = _active_document_ids(workspace_id)
    if not active_doc_ids:
        return []

    vector_store = get_vector_store()

    results = vector_store.similarity_search_with_score(
        query=query,
        k=k,
        filter={
            '$and': [
                {'workspace_id': workspace_id},
                {'doc_id': {'$in': active_doc_ids}},
            ],
        },
    )
    formatted_chunks = []
    for doc, distance_score in results:
        formatted_chunks.append(
            {
                "chunk_id": doc.metadata.get("chunk_id"),
                "doc_id": doc.metadata.get("doc_id"),
                "filename": doc.metadata.get("filename"),
                "page": doc.metadata.get("page"),
                "score": round(float(distance_score), 4),
                "content": doc.page_content,
            }
        )

    return formatted_chunks


def retrieve_vectorless_summaries(workspace_id: str) -> list[dict]:
    """
    vectorless RAG retrieval: fetches document-level digests directly from metadata for broad overview or cross-document synthesis queries
    """
    supabase = get_supabase_client()
    response = (
        supabase.table('doc_summaries')
        .select('doc_id, filename, page_count, summary')
        .eq('workspace_id', workspace_id)
        .execute()
    )
    return response.data or []


def delete_workspace_document(doc_id: str, workspace_id: str) -> bool:
    """Deletes a document from supabase storage, pgvector chunks, and doc_summarizes"""

    supabase = get_supabase_client()
    # lookup storage path from doc_summarizes
    res = (
        supabase.table('doc_summaries')
        .select('storage_path')
        .eq('doc_id', doc_id)
        .eq('workspace_id', workspace_id)
        .execute()
    )
    
    if not res.data:
        return False

    storage_path = res.data[0]['storage_path']

    # This maintenance query deliberately avoids get_vector_store(): constructing
    # PGVector loads the embedding model, which is unnecessary for a DELETE and
    # can make a small production instance return a gateway timeout.
    with get_vector_database_engine().begin() as connection:
        connection.execute(
            text(
                """
                DELETE FROM langchain_pg_embedding
                WHERE cmetadata ->> 'doc_id' = :doc_id
                  AND cmetadata ->> 'workspace_id' = :workspace_id
                """
            ),
            {'doc_id': doc_id, 'workspace_id': workspace_id},
        )

    # Removing this row also makes any orphaned vector row ineligible for
    # retrieval, because retrieval filters by active document ids.
    supabase.table('doc_summaries').delete().eq('doc_id', doc_id).eq(
        'workspace_id', workspace_id
    ).execute()

    # Remove the raw object last so a database failure leaves the document
    # intact and retriable instead of creating hidden vector state.
    supabase.storage.from_('documents').remove([storage_path])

    return True
