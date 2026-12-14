import fakeredis
import redis

from app.cache import ListCache

PARAMS = {"limit": 20, "offset": 0}
PAGE = {"items": [{"product_id": 1}], "total": 1, "limit": 20, "offset": 0}


def test_miss_then_hit():
    cache = ListCache(fakeredis.FakeRedis(decode_responses=True), 30)
    assert cache.get("products", PARAMS) is None
    cache.set("products", PARAMS, PAGE)
    assert cache.get("products", PARAMS) == PAGE


def test_different_params_use_different_keys():
    cache = ListCache(fakeredis.FakeRedis(decode_responses=True), 30)
    cache.set("products", PARAMS, PAGE)
    assert cache.get("products", {"limit": 10, "offset": 0}) is None


def test_entry_expires_after_ttl():
    client = fakeredis.FakeRedis(decode_responses=True)
    cache = ListCache(client, 30)
    cache.set("products", PARAMS, PAGE)
    key = next(k for k in client.keys("catalog:list:*"))
    assert 0 < client.ttl(key) <= 30
    client.delete(key)
    assert cache.get("products", PARAMS) is None


def test_invalidate_drops_only_that_resource():
    cache = ListCache(fakeredis.FakeRedis(decode_responses=True), 30)
    cache.set("products", PARAMS, PAGE)
    cache.set("categories", PARAMS, PAGE)
    cache.invalidate("products")
    assert cache.get("products", PARAMS) is None
    assert cache.get("categories", PARAMS) == PAGE


class _BrokenClient:
    def __init__(self, error: Exception) -> None:
        self._error = error

    def __getattr__(self, name):
        def fail(*args, **kwargs):
            raise self._error

        return fail


def test_redis_down_fails_open_everywhere():
    cache = ListCache(_BrokenClient(redis.ConnectionError("down")), 30)
    assert cache.get("products", PARAMS) is None
    cache.set("products", PARAMS, PAGE)
    cache.invalidate("products")
    assert cache.is_available() is False


def test_redis_timeout_fails_open():
    cache = ListCache(_BrokenClient(redis.TimeoutError("slow")), 30)
    assert cache.get("products", PARAMS) is None
    cache.invalidate("products")


def test_no_client_behaves_as_disabled():
    cache = ListCache(None, 30)
    assert cache.get("products", PARAMS) is None
    cache.set("products", PARAMS, PAGE)
    cache.invalidate("products")
    assert cache.is_available() is False


def test_warning_does_not_include_connection_details(caplog):
    cache = ListCache(_BrokenClient(redis.ConnectionError("redis://user:secret@host")), 30)
    with caplog.at_level("WARNING"):
        cache.get("products", PARAMS)
    assert "secret" not in caplog.text
