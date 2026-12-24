"""The tree must find what a plain list of regular expressions finds."""
import random
import re
import time
import pytest
from autorouting import Router
from autorouting.url import PATTERNS, find_slugs


UUID = "0b5b1f0e-3c5a-4d8e-9f10-ABCDEF012345"
RANKS = {
    "uuid": 0.5, "digit": 1, "alpha": 3, "alnum": 4, "string": 5, "path": 6,
    "any": 7}


def pattern_of(path):
    pattern, last = "", 0
    for start, end, name, matcher in find_slugs(path):
        pattern += re.escape(path[last:start])
        pattern += f"(?P<{name}>{PATTERNS.get(matcher, matcher)})"
        last = end + 1
    return re.compile(pattern + re.escape(path[last:]))


def specificity(path):
    """Flat characters come first, then the variables, then the end."""
    end_of_segment = 9
    ranks, last = [], 0
    for start, end, _, matcher in [*find_slugs(path), (len(path),) * 4]:
        ranks += [
            end_of_segment if char == "/" else 0 for char in path[last:start]]
        ranks.append(RANKS.get(matcher, 2) if end != start else end_of_segment)
        last = end + 1
    return ranks


def random_path(rnd, matchers):
    path = ""
    for number in range(rnd.randint(1, 3)):
        path += "/"
        if rnd.random() < 0.45:
            path += rnd.choice(("me", "new", "1", "12", "ab"))
        else:
            prefix = rnd.choice(("", "", "", "n"))
            suffix = rnd.choice(("", "", "", ".txt", "w"))
            path += f"{prefix}{{v{number}:{rnd.choice(matchers)}}}{suffix}"
    return path


@pytest.mark.parametrize("matchers", (
    ("string",),
    ("string", "digit"),
    ("string", "digit", "alnum", "alpha", r"\d{2}", "[a-z]+"),
    ("string", "digit", "path"),
    ("string", "uuid", "digit", "path"),
))
def test_tree_against_regular_expressions(matchers):
    rnd = random.Random(42)
    segments = ("me", "new", "news", "1", "12", "ab", "x-y", "n", "a.txt",
                UUID, f"n{UUID}", f"{UUID}.txt", f"{UUID}w", UUID[:-1])
    for _ in range(3000):
        paths = {random_path(rnd, matchers) for _ in range(5)}
        paths = [
            path for path in sorted(paths) if path.count(":path") < 2]
        rnd.shuffle(paths)
        router = Router()
        for path in paths:
            router.add(path, "GET", path)

        url = "".join(
            f"/{rnd.choice(segments)}" for _ in range(rnd.randint(1, 3)))
        expected = sorted(
            (path for path in paths if pattern_of(path).fullmatch(url)),
            key=specificity)
        found = router.get(url, "GET")
        if not expected:
            assert found is None, (paths, url)
        else:
            assert found is not None, (paths, url)
            assert specificity(found.component) == specificity(expected[0])
            assert found.params == pattern_of(
                found.component).fullmatch(url).groupdict()


@pytest.mark.parametrize("reverse", (True, False))
def test_tree_most_specific_first(reverse):
    paths = [
        "/user/me", "/user/{x:digit}", "/user/{x}", "/user/{x}.txt",
        "/user/{x}/{y}", "/user/{x}.txt/{y}", "/{x:path}"]
    router = Router()
    for path in sorted(paths, reverse=reverse):
        router.add(path, "GET", path)
    assert router.get("/user/me", "GET").component == "/user/me"
    assert router.get("/user/12", "GET").component == "/user/{x:digit}"
    assert router.get("/user/melanie", "GET").component == "/user/{x}"
    assert router.get("/user/a.txt", "GET").component == "/user/{x}.txt"
    assert router.get("/user/a/b", "GET").component == "/user/{x}/{y}"
    assert router.get("/user/a.txt/b", "GET").component == "/user/{x}.txt/{y}"
    assert router.get("/user/a/b/c", "GET").component == "/{x:path}"


@pytest.mark.parametrize("path, url", (
    ("/{a}-{b}-{c}.html", "/" + "a-" * 4000),
    ("/{a:path}/{b:path}/{c:path}/end", "/a" * 4000),
    ("/{a}/x", "/" + "a" * 8000 + "/y"),
    (r"/{a:[a-z-]+}!", "/" + "a-" * 4000),
))
def test_tree_long_path_is_refused_quickly(path, url):
    router = Router()
    router.add(path, "GET", "component")
    start = time.perf_counter()
    assert router.get(url, "GET") is None
    assert time.perf_counter() - start < 1


@pytest.mark.parametrize("path, url, params", (
    (r"/{year:\d{4}}", "/2026", {"year": "2026"}),
    (r"/{year:\d{4}}/{month:\d{2}}", "/2026/12",
     {"year": "2026", "month": "12"}),
    ("/{x:(?:a|b)c}", "/bc", {"x": "bc"}),
    ("/{x:a|ab}", "/ab", {"x": "ab"}),
))
def test_tree_regular_expressions(path, url, params):
    router = Router()
    router.add(path, "GET", "component")
    assert router.get(url, "GET").params == params


@pytest.mark.parametrize("path", (
    "/{x", "/x}", "/{}", "/{:digit}", "/{x:(}", "/{x}/{x}",
    r"/{x:\d+}-{y}", r"/{x}-{y:\d+}",
))
def test_tree_invalid_path(path):
    router = Router()
    with pytest.raises((ValueError, NameError, re.error)):
        router.add(path, "GET", "component")
    assert len(router) == 0
    assert router.get("/1/2", "GET") is None


def test_tree_flat_path_before_a_regular_expression():
    router = Router()
    router.add("/n{x:[a-z]+}w", "GET", "component A")
    router.add("/new", "GET", "component B")
    assert router.get("/new", "GET").component == "component B"
    assert router.get("/now", "GET").params == {"x": "o"}


@pytest.mark.parametrize("value, component", (
    (UUID, "uuid"),
    (UUID.lower(), "uuid"),
    (UUID[:-1], "string"),
    (UUID + "0", "string"),
    (UUID.replace("-", "0"), "string"),
    ("g" + UUID[1:], "string"),
))
def test_tree_uuid(value, component):
    router = Router()
    router.add("/doc/{x}", "GET", "string")
    router.add("/doc/{x:uuid}", "GET", "uuid")
    router.add("/doc/{x:uuid}.pdf", "GET", "uuid.pdf")
    found = router.get(f"/doc/{value}", "GET")
    assert (found.component, found.params) == (component, {"x": value})
    assert router.get(f"/doc/{UUID}.pdf", "GET").component == "uuid.pdf"


def test_tree_variable_is_not_empty():
    router = Router()
    router.add("/n{x}", "GET", "component")
    assert router.get("/n", "GET") is None
    assert router.get("/n1", "GET").params == {"x": "1"}


@pytest.mark.parametrize("path, url, params", (
    ("/test/file.{ext}", "/test/file.txt", {"ext": "txt"}),
    ("/test/file.{ext}", "/test/file.tar.gz", {"ext": "tar.gz"}),
    ("/test/file.{ext}", "/test/file.", None),
    ("/test/file.{ext}", "/test/file", None),
    ("/test/file.{ext}", "/test/files.txt", None),
    ("/test/file.{ext}", "/test/file.txt/edit", None),
    ("/test/file.{ext}/edit", "/test/file.txt/edit", {"ext": "txt"}),
    ("/test/file.{ext:alpha}", "/test/file.mp3", None),
    ("/test/file.{ext:txt|md}", "/test/file.md", {"ext": "md"}),
    ("/test/file.{ext:txt|md}", "/test/file.pdf", None),
    ("/test/{name}.{ext}", "/test/a.txt", {"name": "a", "ext": "txt"}),
    # The first variable takes all it can.
    ("/test/{name}.{ext}", "/test/a.tar.gz", {"name": "a.tar", "ext": "gz"}),
    ("/test/{name}.{ext}", "/test/.txt", None),
    ("/test/{name}.{ext}", "/test/a", None),
    ("/{x:digit}x{y:digit}.{ext}", "/800x600.png",
     {"x": "800", "y": "600", "ext": "png"}),
    ("/files/{path:path}.{ext}", "/files/a/b.c/d.txt",
     {"path": "a/b.c/d", "ext": "txt"}),
))
def test_tree_text_around_the_variables(path, url, params):
    router = Router()
    router.add(path, "GET", "component", name="file")
    found = router.get(url, "GET")
    if params is None:
        assert found is None
    else:
        assert found.params == params
        assert router.path_for("file", **params) == url


@pytest.mark.parametrize("reverse", (True, False))
def test_tree_text_around_the_variables_order(reverse):
    router = Router()
    for path in sorted((
            "/test/file.txt", "/test/file.{ext}", "/test/{name}.txt",
            "/test/{name}.{ext}", "/test/{name}"), reverse=reverse):
        router.add(path, "GET", path)
    for url, expected in (
            ("/test/file.txt", "/test/file.txt"),
            ("/test/file.md", "/test/file.{ext}"),
            ("/test/other.txt", "/test/{name}.txt"),
            ("/test/other.md", "/test/{name}.{ext}"),
            ("/test/other", "/test/{name}"),
            ("/test/file", "/test/{name}"),
            ("/test/files", "/test/{name}"),
            ("/test/file.", "/test/{name}"),
    ):
        assert router.get(url, "GET").component == expected
