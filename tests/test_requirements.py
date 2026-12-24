"""Requirements as an application uses them, taken from WolfExamples."""
import pytest
from autorouting import Router
from autorouting.matchers import Matcher, Wildcard
from hamcrest import equal_to


class Request:

    def __init__(self, *accepted):
        self.accepted = accepted


class ContentTypeMatcher(Matcher):
    """Returns the negotiated type or None, and not a boolean."""

    def __init__(self, *values):
        self.values = values

    def matches(self, request):
        for accepted in request.accepted:
            if accepted == "*/*":
                return self.values[0]
            if accepted in self.values:
                return accepted
        return None


@pytest.fixture
def negotiation():
    router = Router()
    router.add(
        "/test/negotiate", "GET", "json",
        requirements={"request": ContentTypeMatcher("application/json")})
    router.add(
        "/test/negotiate", "GET", "html", priority=1,
        requirements={"request": ContentTypeMatcher("text/html")})
    return router


@pytest.mark.parametrize("accepted, component", (
    (("application/json",), "json"),
    (("text/html",), "html"),
    # Both match: the priority decides, not the order of the client.
    (("*/*",), "html"),
    (("application/json", "text/html"), "html"),
))
def test_requirements_content_negotiation(negotiation, accepted, component):
    extra = {"request": Request(*accepted)}
    found = negotiation.get("/test/negotiate", "GET", extra=extra)
    assert found.component == component


def test_requirements_content_negotiation_refused(negotiation):
    extra = {"request": Request("image/png")}
    assert negotiation.get("/test/negotiate", "GET", extra=extra) is None
    # What a requirement needs is missing.
    assert negotiation.get("/test/negotiate", "GET", extra={}) is None
    assert negotiation.get("/test/negotiate", "GET") is None


@pytest.fixture
def schemas():
    router = Router()
    router.add("/edit", "GET", "default")
    router.add(
        "/edit", "GET", "schema 2.1.2",
        requirements={"type": Wildcard("schema2.1.2*")})
    router.add(
        "/edit", "GET", "schema 1.1.0",
        requirements={"type": equal_to("schema1.1.0@reha")})
    return router


@pytest.mark.parametrize("type_, component", (
    ("schema2.1.2", "schema 2.1.2"),
    ("schema2.1.2@reha", "schema 2.1.2"),
    ("schema1.1.0@reha", "schema 1.1.0"),
    ("schema1.1.0", "default"),
    ("schema3", "default"),
))
def test_requirements_document_type(schemas, type_, component):
    found = schemas.get("/edit", "GET", extra={"type": type_})
    assert found.component == component


def test_requirements_unused_extra(schemas):
    # An application gives all that it knows, in its own kind of dict.
    class Extra(dict):
        pass

    extra = Extra(request=Request("*/*"), type="schema2.1.2")
    found = schemas.get("/edit", "GET", extra=extra)
    assert found.component == "schema 2.1.2"


def test_requirements_merging(negotiation, schemas):
    merged = negotiation | schemas
    extra = {"request": Request("*/*"), "type": "schema1.1.0@reha"}
    assert merged.get(
        "/test/negotiate", "GET", extra=extra).component == "html"
    assert merged.get("/edit", "GET", extra=extra).component == "schema 1.1.0"


def test_requirements_error_is_not_hidden():

    class BrokenMatcher(Matcher):
        def matches(self, value):
            raise RuntimeError("A bug.")

    router = Router()
    router.add("/", "GET", "component", requirements={"x": BrokenMatcher()})
    with pytest.raises(RuntimeError):
        router.get("/", "GET", extra={"x": 1})
    with pytest.raises(RuntimeError):
        list(router.match("/", "GET", extra={"x": 1}))
