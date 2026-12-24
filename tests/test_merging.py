import re
import pytest
from autorouting import Router, Route, MatchedRoute
from autorouting.url import RouteURL


def test_union():
    router1 = Router()
    router2 = Router()

    router1.add("path/to/{var:digit}", "GET", "component A")
    router1.add("download/{name:path}", "GET", "component C")

    router2.add("path/to/{var}", "GET", "component B")
    router2.add("/path", "GET", "component D")

    router3 = router1 | router2
    assert dict(router3) == {
        'path/to/{var:digit}': {
            'GET': [
                Route(
                    component='component A',
                    requirements={},
                    priority=0
                )
            ]
        },
        'path/to/{var}': {
            'GET': [
                Route(
                    component='component B',
                    requirements={},
                    priority=0
                )
            ]
        },
        'download/{name:path}': {
            'GET': [
                Route(
                    component='component C',
                    requirements={},
                    priority=0
                )
            ]
        },
        '/path': {
            'GET': [
                Route(
                    component='component D',
                    requirements={},
                    priority=0
                )
            ]
        }
    }


def test_inplace_union():
    router1 = Router()
    router2 = Router()

    router1.add("path/to/{var:digit}", "GET", "component A")
    router1.add("download/{name:path}", "GET", "component C")

    router2.add("path/to/{var}", "GET", "component B")
    router2.add("/path", "GET", "component D")

    router2 |= router1
    assert dict(router2) == {
        'path/to/{var:digit}': {
            'GET': [
                Route(
                    component='component A',
                    requirements={},
                    priority=0
                )
            ]
        },
        'path/to/{var}': {
            'GET': [
                Route(
                    component='component B',
                    requirements={},
                    priority=0
                )
            ]
        },
        'download/{name:path}': {
            'GET': [
                Route(
                    component='component C',
                    requirements={},
                    priority=0
                )
            ]
        },
        '/path': {
            'GET': [
                Route(
                    component='component D',
                    requirements={},
                    priority=0
                )
            ]
        }
    }


def test_union_named():
    router1 = Router()
    router2 = Router()

    router1.add("path/to/{var:digit}", "GET", "component A", name="A")
    router2.add("/path", "GET", "component A", name="A")

    with pytest.raises(NameError):
        router1 | router2


def named_and_not():
    named, unnamed = Router(), Router()
    named.add("/users", "GET", "list", name="users")
    unnamed.add("/users", "POST", "create")
    return named, unnamed


@pytest.mark.parametrize("reverse", (False, True))
def test_merging_keeps_the_name(reverse):
    first, second = sorted(
        named_and_not(), key=lambda router: "GET" in router["/users"],
        reverse=reverse)
    merged = first | second
    assert set(merged["/users"]) == {"GET", "POST"}
    assert merged.path_for("users") == "/users"

    first |= second
    assert first == merged
    assert first.path_for("users") == "/users"


@pytest.mark.parametrize("reverse", (False, True))
def test_merging_different_names(reverse):
    names = ["users", "people"]
    if reverse:
        names.reverse()
    first, second = Router(), Router()
    first.add("/users", "GET", "list", name=names[0])
    second.add("/users", "POST", "create", name=names[1])
    with pytest.raises(NameError):
        first | second
    with pytest.raises(NameError):
        first |= second
    assert list(first["/users"]) == ["GET"]
    assert first["/users"].name == names[0]
