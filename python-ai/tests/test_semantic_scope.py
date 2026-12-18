from types import SimpleNamespace

from app.core.config import Settings
from app.services.vector_store import VectorStore


class FakeSearch:
    def __init__(self):
        self.query = None

    def search(self, query, query_params=None):
        self.query = query.query_string()
        return SimpleNamespace(docs=[])


class FakeClient:
    def __init__(self):
        self.search = FakeSearch()

    def execute_command(self, *args):
        return ["idx"]

    def ft(self, name):
        return self.search


class FakeRedis:
    def __init__(self, client):
        self.client = client

    def get(self):
        return self.client

    def search_available(self):
        return True


def test_vector_keys_and_search_are_isolated_by_job_and_jd_version():
    settings = Settings(redis_url="redis://fake", embedding_provider="fake",
                        semantic_dedup_mode="enforce", semantic_index_name="idx-test",
                        semantic_index_prefix="scope:vec:")
    client = FakeClient()
    store = VectorStore(FakeRedis(client), settings)
    store._index_ready = True
    key_a = store._key("a" * 64, 1, "j" * 64)
    key_b = store._key("a" * 64, 2, "j" * 64)
    key_c = store._key("a" * 64, 1, "k" * 64)
    assert len({key_a, key_b, key_c}) == 3
    assert store.search("n" * 32, [0.1] * 1024, 2, "k" * 64) == []
    query = client.search.query
    assert "@job_id:[2 2]" in query and ("@jd_hash:{" + "k" * 64 + "}") in query
