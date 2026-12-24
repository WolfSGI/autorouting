import re
import pytest
from urllib.parse import unquote
from autorouting import Router
from autorouting.url import parse_path, RouteURL


def test_slug_extractor():
    url, slugs = parse_path('/test')
    assert url == '/test'
    assert slugs == {}

    url, slugs = parse_path('/test{bit:string}')
    assert url == '/test{bit}'
    assert slugs == {
        'bit': (
            'string',
            re.compile('^[^/]+$'),
        ),
    }

def test_slug_extractor_duplicate():
    with pytest.raises(NameError) as exc:
        parse_path('/test{bit}/{bit}')

    assert str(exc.value) == "Duplicate variable name in url: bit."


def test_route_url_from_path():
    route = RouteURL.from_path("/test")
    assert route == RouteURL(url='/test', slugs=None)

    route = RouteURL.from_path("/user/{uid}")
    assert route == RouteURL(
        url='/user/{uid}',
        slugs={
            'uid': ('string', re.compile('^[^/]+$'))
        }
    )

    route = RouteURL.from_path("/user/{uid:digit}")
    assert route == RouteURL(
        url='/user/{uid}',
        slugs={
            'uid': ('digit', re.compile('^\\d+$'))
        }
    )

    route = RouteURL.from_path("/user/{uid:^[john|robert]$}")
    assert route == RouteURL(
        url='/user/{uid}',
        slugs={
            'uid': ('regexp', re.compile('^^[john|robert]$$'))
        }
    )


def test_route_url_match():
    route = RouteURL(
        url='/user/{uid}',
        slugs={
            'uid': ('digit', re.compile('^\\d+$'))
        }
    )

    matched, unmatched = route.match(uid="1")
    assert matched == {
        'uid': '1',
    }
    assert unmatched == {}

    with pytest.raises(KeyError) as exc:
        route.match()

    assert str(exc.value) == "'Missing URL variable: uid.'"


def test_route_url_match_regexp():
    route = RouteURL.from_path("/user/{uid:(john|robert)}")
    matched, unmatched = route.match(uid="john")
    assert matched == {"uid": "john"}
    assert unmatched == {}

    matched, unmatched = route.match(uid="robert")
    assert matched == {"uid": "robert"}
    assert unmatched == {}

    with pytest.raises(ValueError) as exc:
        route.match(uid="simon")

    assert str(exc.value) == (
        "'uid' param does not match pattern re.compile('^(john|robert)$')."
    )


def test_route_url_resolve():
    route = RouteURL(
        url='/user/{uid}',
        slugs={
            'uid': ('digit', re.compile('^\\d+$'))
        }
    )

    path, unmatched = route.resolve({"uid": "1"})
    assert path == "/user/1"
    assert unmatched == {}

    path, unmatched = route.resolve({"uid": "1", "page": "2"})
    assert path == "/user/1?page=2"
    assert unmatched == {}

    path, unmatched = route.resolve({"uid": "1", "page": "2"}, qstring=False)
    assert path == "/user/1"
    assert unmatched == {"page": "2"}


@pytest.mark.parametrize("path, expected", (
    ("/user/{uid}", "/user/{uid}"),
    ("/user/{uid:digit}", "/user/{uid}"),
    ("/a/{x:digit}/b/{y:digit}", "/a/{x}/b/{y}"),
    ("/a/{x:digit}/b/{y}", "/a/{x}/b/{y}"),
    ("/a/{x}/b/{y:path}", "/a/{x}/b/{y}"),
))
def test_route_url_from_path_several_variables(path, expected):
    assert RouteURL.from_path(path).url == expected


@pytest.mark.parametrize("path, value, expected", (
    ("/tag/{x}", "caf\u00e9 cr\u00e8me", "/tag/caf%C3%A9%20cr%C3%A8me"),
    ("/tag/{x}", "a?b#c", "/tag/a%3Fb%23c"),
    ("/tag/{x}", "50%", "/tag/50%25"),
    ("/tag/{x}", "a@b:c,d", "/tag/a@b:c,d"),
    ("/tag/{x}", 12, "/tag/12"),
    ("/files/{x:path}", "my docs/a?.txt", "/files/my%20docs/a%3F.txt"),
))
def test_route_url_resolve_encodes_the_values(path, value, expected):
    assert RouteURL.from_path(path).resolve({"x": value}) == (expected, {})


@pytest.mark.parametrize("path, value", (
    ("/a/{x:digit}", "1\n"),
    ("/a/{x}", "b/c"),
    ("/a/{x:john|robert}", "johnny"),
    ("/a/{x:john|robert}", "not robert"),
))
def test_route_url_resolve_wrong_value(path, value):
    with pytest.raises(ValueError):
        RouteURL.from_path(path).resolve({"x": value})


def test_route_url_resolve_query_with_several_values():
    route = RouteURL.from_path("/search")
    path, unmatched = route.resolve({"tag": ["x", "y"], "page": 2})
    assert path == "/search?tag=x&tag=y&page=2"
    assert unmatched == {}


def test_route_url_resolved_url_is_routed_back():
    path = "/a/{x}/b/{y:digit}"
    values = {"x": "caf\u00e9 ?#%", "y": "12"}
    router = Router()
    router.add(path, "GET", "component")
    url, _ = RouteURL.from_path(path).resolve(values)
    # The server decodes the path before the routing.
    assert router.get(unquote(url), "GET").params == values
