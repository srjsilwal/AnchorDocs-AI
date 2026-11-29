from types import SimpleNamespace

from app.rag import retriever
from app.rag import vector_store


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


def test_document_delete_does_not_initialize_the_embedding_vector_store(monkeypatch):
    class FakeTable:
        deleting = False

        def select(self, *_):
            return self

        def delete(self):
            self.deleting = True
            return self

        def eq(self, *_):
            return self

        def execute(self):
            return SimpleNamespace(
                data=[] if self.deleting else [{"storage_path": "workspace/file.pdf"}]
            )

    class FakeSupabase:
        def __init__(self):
            self.table_client = FakeTable()
            self.removed_paths = []

        def table(self, _):
            return self.table_client

        @property
        def storage(self):
            return self

        def from_(self, _):
            return self

        def remove(self, paths):
            self.removed_paths.extend(paths)

    class FakeConnection:
        def __init__(self):
            self.calls = []

        def execute(self, statement, parameters):
            self.calls.append((str(statement), parameters))

    class FakeEngine:
        def __init__(self):
            self.connection = FakeConnection()

        def begin(self):
            return self

        def __enter__(self):
            return self.connection

        def __exit__(self, *_):
            return False

    supabase = FakeSupabase()
    engine = FakeEngine()
    monkeypatch.setattr(retriever, "get_supabase_client", lambda: supabase)
    monkeypatch.setattr(retriever, "get_vector_database_engine", lambda: engine)
    monkeypatch.setattr(
        retriever,
        "get_vector_store",
        lambda: (_ for _ in ()).throw(AssertionError("embeddings must not load")),
    )

    assert retriever.delete_workspace_document("doc-1", "workspace") is True
    assert supabase.removed_paths == ["workspace/file.pdf"]
    assert engine.connection.calls[0][1] == {
        "doc_id": "doc-1",
        "workspace_id": "workspace",
    }


def test_hosted_huggingface_embeddings_use_the_existing_model(monkeypatch):
    created = {}

    def fake_embeddings(**kwargs):
        created.update(kwargs)
        return object()

    monkeypatch.setattr(vector_store.settings, "EMBEDDING_PROVIDER", "huggingface")
    monkeypatch.setattr(vector_store.settings, "HUGGINGFACE_API_KEY", "test-token")
    monkeypatch.setattr(vector_store, "HuggingFaceEndpointEmbeddings", fake_embeddings)
    vector_store.get_embeddings_model.cache_clear()

    vector_store.get_embeddings_model()

    assert created["model"] == "sentence-transformers/all-MiniLM-L6-v2"
    assert created["task"] == "feature-extraction"
    assert created["huggingfacehub_api_token"] == "test-token"
    vector_store.get_embeddings_model.cache_clear()
