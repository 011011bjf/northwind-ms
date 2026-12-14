import pytest


@pytest.fixture
def sample(make_customer):
    make_customer("ALFKI", "Alfreds Futterkiste", city="Berlin", country="Germany", phone="030")
    make_customer("ANATR", "Ana Trujillo Emparedados", city="México D.F.", country="Mexico")
    make_customer("BERGS", "Berglunds snabbköp", city="Luleå", country="Sweden")
    make_customer("BLAUS", "Blauer See Delikatessen", city="Mannheim", country="Germany")
    make_customer("PCT01", "100% Natural_Foods", city="Lyon", country="France")


def test_list_is_paginated_and_ordered_by_code(client, sample):
    body = client.get("/customers").json()
    assert body["total"] == 5 and body["limit"] == 20 and body["offset"] == 0
    assert [c["customer_id"] for c in body["items"]] == ["ALFKI", "ANATR", "BERGS", "BLAUS", "PCT01"]
    assert set(body["items"][0]) == {
        "customer_id", "company_name", "contact_name", "contact_title", "address",
        "city", "region", "postal_code", "country", "phone", "version",
    }


def test_consecutive_pages_do_not_repeat_or_skip(client, sample):
    seen = []
    for offset in (0, 2, 4):
        seen += [c["customer_id"] for c in client.get("/customers", params={"limit": 2, "offset": offset}).json()["items"]]
    assert seen == ["ALFKI", "ANATR", "BERGS", "BLAUS", "PCT01"]


def test_page_out_of_range_is_empty(client, sample):
    body = client.get("/customers", params={"offset": 100}).json()
    assert body["items"] == [] and body["total"] == 5


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"limit": -1}, {"offset": -1}, {"limit": "x"}])
def test_invalid_pagination_is_422(client, params):
    response = client.get("/customers", params=params)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_country_and_city_filters_ignore_case(client, sample):
    germany = client.get("/customers", params={"country": "germany"}).json()
    assert [c["customer_id"] for c in germany["items"]] == ["ALFKI", "BLAUS"] and germany["total"] == 2
    berlin = client.get("/customers", params={"city": "BERLIN"}).json()
    assert [c["customer_id"] for c in berlin["items"]] == ["ALFKI"]
    both = client.get("/customers", params={"country": "Germany", "city": "Mannheim"}).json()
    assert [c["customer_id"] for c in both["items"]] == ["BLAUS"]


def test_filter_without_matches_is_an_empty_list(client, sample):
    response = client.get("/customers", params={"country": "Atlantis"})
    assert response.status_code == 200
    assert response.json()["items"] == [] and response.json()["total"] == 0


def test_search_is_partial_and_ignores_case(client, sample):
    found = client.get("/customers", params={"search": "FUTTER"}).json()
    assert [c["customer_id"] for c in found["items"]] == ["ALFKI"]
    assert client.get("/customers", params={"search": "  berg "}).json()["total"] == 1


@pytest.mark.parametrize("pattern,expected", [("%", ["PCT01"]), ("_", ["PCT01"]), ("100%", ["PCT01"]), ("\\", [])])
def test_search_treats_wildcards_as_literals(client, sample, pattern, expected):
    found = client.get("/customers", params={"search": pattern}).json()
    assert [c["customer_id"] for c in found["items"]] == expected


def test_blank_search_is_ignored(client, sample):
    assert client.get("/customers", params={"search": "   "}).json()["total"] == 5


@pytest.mark.parametrize("params", [{"country": "x" * 16}, {"city": "x" * 16}, {"search": "x" * 41}])
def test_too_long_filters_are_422(client, params):
    assert client.get("/customers", params=params).status_code == 422


def test_detail_has_etag_and_all_fields(client, sample):
    response = client.get("/customers/ALFKI")
    assert response.status_code == 200
    assert response.headers["ETag"] == '"1"'
    assert response.json()["company_name"] == "Alfreds Futterkiste"
    assert response.json()["region"] is None


def test_detail_ignores_case_of_the_code(client, sample):
    lower, upper = client.get("/customers/alfki"), client.get("/customers/ALFKI")
    assert lower.status_code == 200 and lower.json() == upper.json()


@pytest.mark.parametrize("code", ["ZZZZZ", "ab", "TOOLONGCODE", "A-B-C", "%20"])
def test_unknown_or_malformed_code_is_404(client, sample, code):
    response = client.get(f"/customers/{code}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_second_listing_comes_from_the_cache(client, sample, fake_redis):
    client.get("/customers")
    keys = fake_redis.keys("customers:list:*")
    assert len(keys) == 1
    fake_redis.set(keys[0], '{"items": [], "total": 0, "limit": 20, "offset": 0}')
    assert client.get("/customers").json()["total"] == 0  # servido desde Redis, no desde la base de datos


def test_reads_do_not_need_the_write_key(client, sample):
    assert client.get("/customers").status_code == 200
    assert client.get("/customers/ALFKI").status_code == 200


def test_non_ascii_look_alike_of_an_existing_code_is_not_found(client, sample):
    for encoded in ("alfk%C4%B1", "ALFK%C4%B0", "ABC%C3%9F"):  # alfkı, ALFKİ, ABCß
        assert client.get(f"/customers/{encoded}").status_code == 404
