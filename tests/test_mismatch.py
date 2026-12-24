import pytest
from autorouting import Mismatch, Router
from hamcrest import equal_to


IS_JSON = equal_to("json")
IS_HTML = equal_to("html")
IS_LOCAL = equal_to("localhost")


@pytest.fixture
def router():
    router = Router()
    router.add("/user/me", "GET", "me")
    router.add("/user/{uid}", "GET", "show")
    router.add("/user/{uid}", "POST", "update")
    router.add("/export", "GET", "json", requirements={
        "format": IS_JSON, "host": IS_LOCAL})
    router.add(
        "/export", "GET", "html", priority=1, requirements={"format": IS_HTML})
    return router


def test_mismatch_unknown_path(router):
    assert router.get_mismatch("/unknown", "GET") == Mismatch("/unknown")
    assert Router().get_mismatch("/", "GET") == Mismatch("/", (), ())


def test_mismatch_unknown_namespace(router):
    assert router.get_mismatch("/user/1", "DELETE") == Mismatch(
        "/user/1", namespaces=("GET", "POST"))


def test_mismatch_most_specific_path(router):
    # "me" is not a user id, even if the other path accepts a POST.
    assert router.get("/user/me", "POST") is None
    assert router.get_mismatch("/user/me", "POST").namespaces == ("GET",)


@pytest.mark.parametrize("extra, refused", (
    # In the order of the routes: the highest priority first.
    ({"format": "csv", "host": "localhost"},
     ({"format": IS_HTML}, {"format": IS_JSON})),
    ({"format": "json", "host": "other"},
     ({"format": IS_HTML}, {"host": IS_LOCAL})),
    # What is missing is refused.
    ({"host": "localhost"}, ({"format": IS_HTML}, {"format": IS_JSON})),
    (None, ({"format": IS_HTML}, {"format": IS_JSON, "host": IS_LOCAL})),
))
def test_mismatch_requirements(router, extra, refused):
    assert router.get("/export", "GET", extra=extra) is None
    assert router.get_mismatch("/export", "GET", extra=extra) == Mismatch(
        "/export", ("GET",), refused)


@pytest.mark.parametrize("path, namespace, extra", (
    ("/user/1", "GET", None),
    ("/export", "GET", {"format": "html"}),
    ("/export", "GET", {"format": "json", "host": "localhost"}),
))
def test_mismatch_none_if_there_is_a_route(router, path, namespace, extra):
    assert router.get(path, namespace, extra=extra)
    assert router.get_mismatch(path, namespace, extra=extra) is None
