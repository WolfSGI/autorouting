import copy
import pytest
from autorouting import Router


class NamedRouter(Router):
    pass


@pytest.fixture
def router():
    router = NamedRouter()
    router.add("/a", "GET", "A", name="a")
    return router


def test_router_delete(router):
    router.add("/b", "GET", "B")
    del router["/a"]
    assert list(router) == ["/b"]
    assert router.get("/a", "GET") is None
    assert router.get("/b", "GET").component == "B"
    assert router.get_by_name("a") is None
    # The name can be used again.
    router.add("/c", "GET", "C", name="a")

    with pytest.raises(KeyError):
        del router["/unknown"]


@pytest.mark.parametrize("duplicate", (Router.copy, copy.copy))
def test_router_copy(router, duplicate):
    copied = duplicate(router)
    assert type(copied) is NamedRouter
    copied.add("/a", "POST", "other", name="a")
    copied.add("/b", "GET", "B")
    assert copied.get("/a", "GET").component == "A"
    assert router.get("/a", "POST") is None
    assert router.get("/b", "GET") is None


def test_router_or_keeps_the_operands(router):
    other = Router()
    other.add("/a", "POST", "B", name="a")
    merged = router | other
    assert type(merged) is NamedRouter
    assert merged.get("/a", "GET").component == "A"
    assert merged.get("/a", "POST").component == "B"
    assert router.get("/a", "POST") is None
    assert other.get("/a", "GET") is None


def test_router_ior_refused_changes_nothing(router):
    other = Router()
    other.add("/b", "GET", "B")
    other.add("/c", "GET", "C", name="a")
    with pytest.raises(NameError):
        router |= other
    assert list(router) == ["/a"]
    assert router.get("/b", "GET") is None


@pytest.mark.parametrize("operand", (3, {}, None))
def test_router_or_wrong_type(router, operand):
    with pytest.raises(TypeError):
        router | operand


def test_router_add_refused_changes_nothing(router):
    router.add("/b", "GET", "B")
    with pytest.raises(ValueError):
        router.add("/b", "GET", "B", name="b")
    assert router["/b"].name is None
    assert router.get_by_name("b") is None


def test_router_without_name(router):
    router.add("/b", "GET", "B")
    assert router.get_by_name(None) is None
