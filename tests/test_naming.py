import re
import pytest
from uuid import uuid4
from autorouting import Router, MatchedRoute
from autorouting.url import RouteURL
from hamcrest import equal_to


def test_route_naming():
    router = Router()
    router.add("path/to/{var:digit}", "Component", "component A", name="A")
    url = router.get_by_name('A')
    assert url == RouteURL(
        url='path/to/{var}',
        slugs={'var': ('digit', re.compile('^\\d+$'))}
    )


def test_route_naming_duplicate_different_group():
    router = Router()
    router.add("path/to/{var:digit}", "Component", "component A", name="A")

    with pytest.raises(NameError) as exc:
        router.add("path/to/A", "Component", "component A", name="A")

    assert str(exc.value).endswith("name 'A' is already in use.")


def test_route_naming_duplicate_same_group():
    router = Router()
    router.add(
        "path/to/{var:digit}", "Component", "component A",
        name="A", requirements={'user': equal_to('admin')}, priority=1)
    router.add(
        "path/to/{var:digit}", "Component", "component B", name="A")

    url = router.get_by_name('A')
    assert url == RouteURL(
        url='path/to/{var}',
        slugs={'var': ('digit', re.compile('^\\d+$'))}
    )

    found = router.get("path/to/1", "Component")
    assert found == MatchedRoute(
        path='path/to/1',
        namespace='Component',
        component='component B',
        params={'var': '1'}
    )

    found = router.get("path/to/1", "Component", extra={"user": "admin"})
    assert found == MatchedRoute(
        path='path/to/1',
        namespace='Component',
        component='component A',
        params={'var': '1'}
    )


@pytest.mark.parametrize("names", (("users", None), (None, "users")))
def test_route_naming_optional(names):
    router = Router()
    for namespace, name in zip(("GET", "POST"), names):
        router.add("/users", namespace, namespace.lower(), name=name)
    assert router["/users"].name == "users"
    assert router.path_for("users") == "/users"
    assert router.get("/users", "GET").component == "get"
    assert router.get("/users", "POST").component == "post"


def test_route_naming_conflict_after_unnamed():
    router = Router()
    router.add("/users", "GET", "list", name="users")
    router.add("/users", "POST", "create")
    with pytest.raises(NameError):
        router.add("/users", "PUT", "replace", name="people")
    assert list(router["/users"]) == ["GET", "POST"]
    assert router["/users"].name == "users"
    assert router.get_by_name("people") is None


@pytest.fixture
def named_router():
    router = Router()
    router.add("/about", "GET", "about", name="about")
    router.add("/tag/{name}", "GET", "tag", name="tag")
    router.add("/a/{x:digit}/b/{y}", "GET", "a", name="a")
    return router


@pytest.mark.parametrize("name, variables, expected", (
    ("about", {}, "/about"),
    ("about", {"page": 2}, "/about?page=2"),
    ("tag", {"name": "caf\u00e9"}, "/tag/caf%C3%A9"),
    ("tag", {"name": 12}, "/tag/12"),
    ("a", {"x": 1, "y": "b"}, "/a/1/b/b"),
    ("a", {"y": "b", "z": ["c", "d"], "x": 1}, "/a/1/b/b?z=c&z=d"),
    ("unknown", {}, None),
))
def test_path_for(named_router, name, variables, expected):
    assert named_router.path_for(name, **variables) == expected


@pytest.mark.parametrize("variables, error", (
    ({"x": 1}, KeyError),
    ({"x": "one", "y": 2}, ValueError),
    ({"x": "", "y": 2}, ValueError),
    ({"x": 1, "y": "b/c"}, ValueError),
))
def test_path_for_wrong_variables(named_router, variables, error):
    with pytest.raises(error):
        named_router.path_for("a", **variables)


def test_path_for_uuid():
    router = Router()
    router.add("/doc/{uid:uuid}", "GET", "component", name="doc")
    uid = uuid4()
    assert router.path_for("doc", uid=uid) == f"/doc/{uid}"
    assert router.path_for("doc", uid=str(uid)) == f"/doc/{uid}"
    for value in ("", "12", f"{uid}0", uid.hex, f"{uid}\n"):
        with pytest.raises(ValueError):
            router.path_for("doc", uid=value)
