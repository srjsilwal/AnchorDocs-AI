from types import SimpleNamespace

from app.rag import retriever


def test_retrieval_returns_all_matches_and_excludes_deleted_documents(monkeypatch):
    first = SimpleNamespace(
        page_content="AnchorDocs project details",
        metadata={
            "chunk_id": "active:p1:c0",
            "doc_id": "active",
            "filename": "resume.pdf",
            "page": 1,
        },
    )
    second = SimpleNamespace(
        page_content="Three-tier web app project details",
        metadata={
            "chunk_id": "active:p1:c1",
            "doc_id": "active",
            "filename": "resume.pdf",
            "page": 1,
        },
    )

    class FakeVectorStore:
        def similarity_search_with_score(self, **kwargs):
            self.kwargs = kwargs
            return [(first, 0.1), (second, 0.2)]

    store = FakeVectorStore()
    monkeypatch.setattr(retriever, "_active_document_ids", lambda _: ["active"])
    monkeypatch.setattr(retriever, "get_vector_store", lambda: store)

    chunks = retriever.retrieve_vector_chunks("projects", "demo-workspace")

    assert [chunk["chunk_id"] for chunk in chunks] == ["active:p1:c0", "active:p1:c1"]
    assert store.kwargs["filter"] == {
        "$and": [
            {"workspace_id": "demo-workspace"},
            {"doc_id": {"$in": ["active"]}},
        ],
    }


def test_retrieval_skips_vector_store_when_workspace_has_no_active_documents(monkeypatch):
    monkeypatch.setattr(retriever, "_active_document_ids", lambda _: [])
    monkeypatch.setattr(
        retriever,
        "get_vector_store",
        lambda: (_ for _ in ()).throw(AssertionError("vector store should not be used")),
    )

    assert retriever.retrieve_vector_chunks("projects", "demo-workspace") == []
