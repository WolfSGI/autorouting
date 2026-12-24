# autorouting

A fast router: it finds the component registered for a path and a namespace,
such as an HTTP method, and builds the URLs back.

It is written in Cython. Its tree comes from
[autoroutes](https://github.com/pyrates/autoroutes), by Yohan Boniface.

## Routes

```python
from autorouting import Router

router = Router()
router.add("/user/{uid}", "GET", "show")
router.add("/user/{uid}", "POST", "update")
router.add("/user/me", "GET", "show me")

route = router.get("/user/12", "GET")
assert route.component == "show"
assert route.params == {"uid": "12"}

assert router.get("/user/12", "DELETE") is None
```

**The most specific path is used**, whatever the order of registration:

```python
assert router.get("/user/me", "GET").component == "show me"
assert router.get("/user/melanie", "GET").component == "show"
```

## Variables

| Matcher     | Accepts                                     |
|-------------|---------------------------------------------|
| `{x}`       | anything but a slash (`string`)             |
| `{x:digit}` | digits                                      |
| `{x:alpha}` | letters from a to z                         |
| `{x:alnum}` | letters, digits and underscores             |
| `{x:uuid}`  | a UUID, like the ones of the `uuid` module  |
| `{x:path}`  | anything, including slashes                 |
| `{x:any}`   | the same, or nothing                        |
| `{x:\d{4}}` | a regular expression                        |

```python
router.add(r"/archive/{year:\d{4}}", "GET", "archive")
assert router.get("/archive/2026", "GET").params == {"year": "2026"}
assert router.get("/archive/all", "GET") is None
```

A regular expression must be the only variable of its segment. The values are
always strings.

Two paths that match the same requests must be written the same way. This
raises a `ValueError`, since `/user/{uid}` is already there:

```python
try:
    router.add("/user/{name}", "GET", "other")
except ValueError:
    pass
else:
    raise AssertionError
```

## Priorities and requirements

Several routes can share a path and a namespace. The highest priority is used
first, then the one with the most requirements:

```python
from autorouting.matchers import Wildcard

router.add("/", "GET", "home")
router.add(
    "/", "GET", "shop", requirements={"host": Wildcard("shop.*")})

extra = {"host": "shop.example.com"}
assert router.get("/", "GET", extra=extra).component == "shop"
assert router.get("/", "GET").component == "home"
assert [
    route.component for route in router.match("/", "GET", extra=extra)
] == ["shop", "home"]
```

A requirement is any object with a `matches(value)` method, like the matchers
of PyHamcrest.

## When there is no route

`get` returns None. Then, `get_group` returns what is registered for the path:
its routes, by namespace.

```python
from hamcrest import equal_to

# The path is unknown.
assert router.get_group("/unknown") is None

# It is known, but not for DELETE.
group = router.get_group("/user/12")
assert list(group) == ["GET", "POST"]

# It is known for GET, but the only route refuses this format.
is_json = equal_to("json")
router.add("/export", "GET", "export", requirements={"format": is_json})
(route,) = router.get_group("/export")["GET"]
assert route.get_unmet_requirements({"format": "csv"}) == {"format": is_json}
assert route.get_unmet_requirements({"format": "json"}) == {}
```

With HTTP methods as namespaces, this is a 404, a 405 with its `Allow` header,
and what the requirement means: the router does not know.

## URLs

```python
router.add("/tag/{name}/{page:digit}", "GET", "tag", name="tag")

assert router.path_for("tag", name="a b?", page=2) == "/tag/a%20b%3F/2"
assert router.path_for("tag", name="a", page=2, sort="date") == (
    "/tag/a/2?sort=date")
assert router.path_for("unknown") is None
```

The name is the one of the path, shared by all its routes. It can be given with
any of them, and the others can leave it out. Two different names for the same
path, or the same name for two paths, raise a `NameError`. Merging routers with
`|` follows the same rules, whatever their order:

```python
router.add("/users", "GET", "list", name="users")
router.add("/users", "POST", "create")
assert router["/users"].name == "users"
assert router.path_for("users") == "/users"
```

The values are checked and encoded. Those that are not in the path go to the
query. A missing one raises a `KeyError`, and a wrong one a `ValueError`.

## Only the paths

`PathTree` is the tree used by `Router`. It is enough if all you need is to
find any value from a path:

```python
from autorouting import PathTree

tree = PathTree()
tree.add("/user/{uid:digit}", "user")
tree.add("/files/{path:path}", "file")

assert tree.match("/user/12") == ("user", {"uid": "12"})
assert tree.match("/about") == (None, None)
```

A path is registered once. The variables and the order are the same as those
of a `Router`.

## Merging

`|` creates a router, and leaves the others untouched. `|=` updates one. If
two routes are in conflict, an error is raised and nothing changes.

```python
other = Router()
other.add("/about", "GET", "about")

merged = router | other
assert merged.get("/about", "GET").component == "about"
assert router.get("/about", "GET") is None
```

A router is used like a dict of paths: `router[path]`, `del router[path]`,
`len(router)`, `router.copy()`.
