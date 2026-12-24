import pytest
from autorouting import Router
from hamcrest import equal_to


IS_JSON = equal_to("json")
IS_LOCAL = equal_to("localhost")


@pytest.fixture
def router():
    router = Router()
    router.add("/user/me", "GET", "me")
    router.add("/user/{uid}", "GET", "show", name="user")
    router.add("/user/{uid}", "POST", "update", name="user")
    router.add("/export", "GET", "json", requirements={
        "format": IS_JSON, "host": IS_LOCAL})
    router.add("/export", "GET", "first", priority=1)
    return router


def test_group_unknown_path(router):
    assert router.get_group("/unknown") is None
    assert Router().get_group("/") is None


def test_group_of_a_path(router):
    group = router.get_group("/user/1")
    assert group is router["/user/{uid}"]
    assert list(group) == ["GET", "POST"]
    assert group.name == "user"


def test_group_most_specific_path(router):
    # "me" is not a user id, even if the other path accepts a POST.
    assert list(router.get_group("/user/me")) == ["GET"]
    assert router.get("/user/me", "POST") is None


def test_group_order_of_the_routes(router):
    routes = router.get_group("/export")["GET"]
    assert [route.component for route in routes] == ["first", "json"]


@pytest.mark.parametrize("extra, unmet", (
    ({"format": "json", "host": "localhost"}, {}),
    ({"format": "csv", "host": "localhost"}, {"format": IS_JSON}),
    ({"format": "csv", "host": "other"}, {
        "format": IS_JSON, "host": IS_LOCAL}),
    # What is missing is refused.
    ({"format": "json"}, {"host": IS_LOCAL}),
    (None, {"format": IS_JSON, "host": IS_LOCAL}),
))
def test_group_unmet_requirements(router, extra, unmet):
    first, route = router.get_group("/export")["GET"]
    assert route.get_unmet_requirements(extra) == unmet
    assert first.get_unmet_requirements(extra) == {}
