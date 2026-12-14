import fakeredis
import redis

from app.cache import ListCache

PARAMS = {"limit": 20, "offset": 0}
PAGE = {"items": [{"customer_id": 1}], "total": 1, "limit": 20, "offset": 0}


def test_miss_then_hit():
    cache = ListCache(fakeredis.FakeRedis(decode_responses=True), 30)
    assert cache.get("customers", PARAMS) is None
    cache.set("customers", PARAMS, PAGE)
    assert cache.get("customers", PARAMS) == PAGE


def test_different_params_use_different_keys():
    cache = ListCache(fakeredis.FakeRedis(decode_responses=True), 30)
    cache.set("customers", PARAMS, PAGE)
    assert cache.get("customers", {"limit": 10, "offset": 0}) is None


def test_entry_expires_after_ttl():
    client = fakeredis.FakeRedis(decode_responses=True)
    cache = ListCache(client, 30)
    cache.set("customers", PARAMS, PAGE)
    key = next(k for k in client.keys("customers:list:*"))
    assert 0 < client.ttl(key) <= 30
    client.delete(key)
    assert cache.get("customers", PARAMS) is None


def test_invalidate_drops_only_that_resource():
    cache = ListCache(fakeredis.FakeRedis(decode_responses=True), 30)
    cache.set("customers", PARAMS, PAGE)
    cache.set("categories", PARAMS, PAGE)
    cache.invalidate("customers")
    assert cache.get("customers", PARAMS) is None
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
    assert cache.get("customers", PARAMS) is None
    cache.set("customers", PARAMS, PAGE)
    cache.invalidate("customers")
    assert cache.is_available() is False


def test_redis_timeout_fails_open():
    cache = ListCache(_BrokenClient(redis.TimeoutError("slow")), 30)
    assert cache.get("customers", PARAMS) is None
    cache.invalidate("customers")


def test_no_client_behaves_as_disabled():
    cache = ListCache(None, 30)
    assert cache.get("customers", PARAMS) is None
    cache.set("customers", PARAMS, PAGE)
    cache.invalidate("customers")
    assert cache.is_available() is False


def test_warning_does_not_include_connection_details(caplog):
    cache = ListCache(_BrokenClient(redis.ConnectionError("redis://user:secret@host")), 30)
    with caplog.at_level("WARNING"):
        cache.get("customers", PARAMS)
    assert "secret" not in caplog.text


# ---------- Corte temporal: con Redis caído solo la primera petición espera el timeout ----------


class _Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class _FlakyClient:
    """Cliente que cuenta las llamadas y falla mientras `down` sea verdadero."""

    def __init__(self, healthy) -> None:
        self._healthy = healthy
        self.down = True
        self.calls = 0

    def __getattr__(self, name):
        def call(*args, **kwargs):
            self.calls += 1
            if self.down:
                raise redis.TimeoutError("slow")
            return getattr(self._healthy, name)(*args, **kwargs)

        return call


def _flaky_cache(clock: _Clock, cooldown: float = 10.0):
    client = _FlakyClient(fakeredis.FakeRedis(decode_responses=True))
    return client, ListCache(client, 30, cooldown_seconds=cooldown, clock=clock)


def test_after_a_failure_redis_is_not_tried_again_during_the_cooldown():
    clock = _Clock()
    client, cache = _flaky_cache(clock)
    assert cache.get("customers", PARAMS) is None
    calls_after_first_failure = client.calls
    assert calls_after_first_failure >= 1

    clock.now += 5  # sigue dentro del enfriamiento
    assert cache.get("customers", PARAMS) is None
    cache.set("customers", PARAMS, PAGE)
    cache.invalidate("customers")
    assert client.calls == calls_after_first_failure


def test_redis_is_tried_again_once_the_cooldown_ends():
    clock = _Clock()
    client, cache = _flaky_cache(clock, cooldown=10.0)
    cache.get("customers", PARAMS)
    calls_after_first_failure = client.calls

    clock.now += 10.5
    cache.get("customers", PARAMS)
    assert client.calls > calls_after_first_failure


def test_cache_works_again_after_redis_recovers():
    clock = _Clock()
    client, cache = _flaky_cache(clock)
    cache.get("customers", PARAMS)  # falla y abre el corte

    client.down = False
    clock.now += 10.5
    cache.set("customers", PARAMS, PAGE)
    assert cache.get("customers", PARAMS) == PAGE


def test_a_successful_ping_closes_the_cooldown_immediately():
    clock = _Clock()
    client, cache = _flaky_cache(clock)
    cache.get("customers", PARAMS)  # abre el corte

    client.down = False
    assert cache.is_available() is True
    cache.set("customers", PARAMS, PAGE)  # sin esperar a que termine el enfriamiento
    assert cache.get("customers", PARAMS) == PAGE


def test_a_failed_ping_opens_the_cooldown():
    clock = _Clock()
    client, cache = _flaky_cache(clock)
    assert cache.is_available() is False
    calls = client.calls
    cache.get("customers", PARAMS)
    assert client.calls == calls


def test_the_failure_is_logged_once_not_on_every_skipped_call(caplog):
    clock = _Clock()
    _, cache = _flaky_cache(clock)
    with caplog.at_level("WARNING"):
        for _ in range(5):
            cache.get("customers", PARAMS)
    assert caplog.text.count("Caché no disponible") == 1
