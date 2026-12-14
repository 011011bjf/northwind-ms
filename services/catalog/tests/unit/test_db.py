import pytest

from app.db import MAX_OVERFLOW, POOL_SIZE, build_engine

URL = "postgresql+psycopg://u:p@127.0.0.1:1/x"


def test_pool_is_small_and_bounded():
    pool = build_engine(URL, 3).pool
    assert pool.size() == POOL_SIZE == 5
    assert pool._max_overflow == MAX_OVERFLOW == 10


@pytest.mark.parametrize("connect_timeout,expected", [(3, 3), (0.2, 1), (2.5, 3), (10, 10)])
def test_waiting_for_a_free_connection_never_outlasts_connecting(connect_timeout, expected):
    engine = build_engine(URL, connect_timeout)
    assert engine.pool.timeout() == expected


def test_pool_size_can_be_overridden_for_tests():
    pool = build_engine(URL, 3, pool_size=1, max_overflow=0).pool
    assert pool.size() == 1 and pool._max_overflow == 0
