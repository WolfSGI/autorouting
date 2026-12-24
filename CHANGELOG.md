# Changelog

## 0.4 (2026-12-24)

### Breaking changes

- The package is compiled: installing it from the sources needs a compiler.
- The most specific path is used, not the first one registered.
- Two paths that match the same requests, like `/user/{id}` and
  `/user/{name}`, raise a `ValueError`: only one of them gave its variables.
- A regular expression must be the only variable of its segment.
- `Router` is not a `dict` anymore, but is still used like one.
- `alpha` and `alnum` only accept what `RouteURL` accepts: `é` is not an
  `alpha`, and `_` is an `alnum`.
- `RouteURL.resolve` encodes the values, and repeats the lists in the query.
- `RouteURL` is not a tuple anymore. It still has `url` and `slugs`.
- `extract_slugs` and `unslugify` are replaced by `parse_path`.
- `Wildcard` is case sensitive on all the systems.
- `autoroutes` and `frozendict` are not dependencies anymore.
- A `Route` cannot be pickled or deep-copied anymore.

### Fixes

- Some valid paths were not found: with `/folders/new` and `/folders/{id}`,
  `/folders/newsletter` gave nothing.
- `RouteURL.from_path` lost what followed the first typed variable, in
  `/a/{x:digit}/b/{y:digit}`.
- `RouteURL` accepted `johnny` for `{x:john|robert}`, and a final line feed.
- `/n{x}` accepted `/n`, with an empty variable.
- The regular expressions can have curly brackets, like `\d{4}`.
- `del router[path]`, `copy()` and `copy.copy()` were not working.
- A refused route, or a refused `|=`, leaves nothing behind.
- `get_by_name(None)` returned the last route without a name.
- A route without a name can be added to a path that has one: it raised a
  `NameError`, unless it was added first. The same goes for merging.

### Other changes

- `{x:uuid}` accepts a UUID.
- `PathTree` finds any value from a path, without the rest of `Router`.
- `Router.get_group` returns the routes of a path by namespace, and
  `Route.get_unmet_requirements` those of its requirements that are not
  fulfilled. They tell why there is no route.
- `Router.path_for` returns the URL of a named route.
- Finding a route takes about half the time, and building a URL about six
  times less.
