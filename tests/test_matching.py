import pytest
from autorouting import Router, Route, MatchedRoute


router = Router()

router.add("path/to/{var:digit}", "GET", "component A")
router.add("path/to/{var}", "GET", "component B")
router.add("download/{name:path}", "GET", "component C")
router.add("/path", "GET", "component D")


def test_route_matching():
    assert router.get("path/to/1", "GET") == (
        "path/to/1",
        "GET",
        "component A",
        {"var": "1"}
    )

    assert router.get("path/to/abc", "GET") == (
        "path/to/abc",
        "GET",
        "component B",
        {"var": "abc"}
    )

    assert router.get("download/file", "GET") == (
        "download/file",
        "GET",
        "component C",
        {"name": "file"}
    )


def test_route_matched_value():
    found = router.get("/path", "GET")
    assert isinstance(found, MatchedRoute)
    assert found == ("/path", "GET", "component D", {})
    assert found == MatchedRoute(
        path="/path",
        namespace="GET",
        component="component D",
        params={}
    )


def test_no_match():
    assert router.get("unknown/test", "GET") is None


def test_description():
    assert dict(router) == {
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


@pytest.mark.parametrize("path", (
    "/user/{name}",
    "/user/{uid:string}",
    "/user/{name:string}",
))
@pytest.mark.parametrize("namespace", ("GET", "POST"))
def test_same_path_with_other_variables(path, namespace):
    router = Router()
    router.add("/user/{uid}", "GET", "component A")
    with pytest.raises(ValueError):
        router.add(path, namespace, "component B")

    # The first route still works.
    assert list(router) == ["/user/{uid}"]
    assert router.get("/user/1", "GET").params == {"uid": "1"}


def test_same_regular_expression_with_other_variables():
    router = Router()
    router.add(r"/{x:\d+}/new", "GET", "component A")
    router.add(r"/{x:\d+}", "GET", "component B")
    assert router.get("/1", "GET").component == "component B"
    assert router.get("/1/new", "GET").component == "component A"
    with pytest.raises(ValueError):
        router.add(r"/{y:\d+}", "POST", "component C")


def test_similar_paths_with_other_variables():
    router = Router()
    router.add("/user/{uid}", "GET", "component A")
    router.add("/user/{uid}", "POST", "component B")
    router.add("/user/{name}/edit", "GET", "component D")
    router.add("/user/{number:digit}", "GET", "component C")

    assert router.get("/user/a", "GET").params == {"uid": "a"}
    assert router.get("/user/a", "POST").params == {"uid": "a"}
    assert router.get("/user/1", "GET").params == {"number": "1"}
    assert router.get("/user/a/edit", "GET").params == {"name": "a"}
