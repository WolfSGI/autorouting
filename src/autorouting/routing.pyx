# cython: language_level=3
# The tree (Edge and Node) comes from autoroutes, by Yohan Boniface.
# See LICENSE.autoroutes.
cimport cython
from collections.abc import Collection, MutableMapping
from typing import Any, ClassVar, Mapping, NamedTuple
from cpython cimport bool
from cpython.unicode cimport PyUnicode_Tailmatch, PyUnicode_Substring
import re
from types import MappingProxyType
from autorouting.url cimport RouteURL, is_uuid
from autorouting.url import PATTERNS, find_slugs, parse_path


cdef enum:
    MATCH_DIGIT = 1, MATCH_ALNUM, MATCH_NOSLASH, MATCH_ALPHA,
    MATCH_UUID, MATCH_ALL, MATCH_ANY, MATCH_REGEX

MATCH_TYPES = {
    'alnum': MATCH_ALNUM,
    'alpha': MATCH_ALPHA,
    'any': MATCH_ANY,
    'digit': MATCH_DIGIT,
    'path': MATCH_ALL,
    'string': MATCH_NOSLASH,
    'uuid': MATCH_UUID,
}

# From the most specific to the most general.
RANKS = {
    0: 0,
    MATCH_UUID: 1,
    MATCH_DIGIT: 2,
    MATCH_REGEX: 3,
    MATCH_ALPHA: 4,
    MATCH_ALNUM: 5,
    MATCH_NOSLASH: 6,
    MATCH_ALL: 7,
    MATCH_ANY: 8,
}


def edge_rank(edge):
    # A prefix is a flat string: two edges never have the same.
    return 0 if edge.prefix else RANKS[edge.match_type]


cdef int common_root_len(string1, string2):
    cdef unsigned int bound, i
    bound = min(len(string1), len(string2))
    for i in range(bound):
        if string1[i] != string2[i]:
            return i
    else:
        return bound


@cython.final
cdef class Search:
    """What was found so far, and where nothing can be found."""
    cdef list values
    # For an edge and an end, how far its shorter values were tried in vain.
    # Without it, the time to refuse a long path would explode.
    cdef dict failed

    def __cinit__(self):
        self.values = []


@cython.final
cdef class Edge:
    cdef public str pattern
    cdef public str regex
    cdef int placeholder_start
    cdef int placeholder_end
    cdef unsigned int pattern_len
    cdef public str prefix
    cdef public str suffix
    cdef unsigned int prefix_len
    cdef signed int suffix_len
    cdef public Node child
    cdef public unsigned int match_type
    cdef object fullmatch
    cdef bint ends_segment

    def __init__(self, pattern, child):
        self.pattern = pattern
        self.child = child
        self.compile()

    def __repr__(self):
        return '<Edge {}>'.format(self.pattern)

    cdef branch_at(self, unsigned int prefix_len):
        cdef:
            Node new_child = Node()
            str rest = self.pattern[prefix_len:]
        new_child.connect(self.child, rest)
        self.child = new_child
        new_child.compile()
        self.pattern = self.pattern[:prefix_len]
        self.compile()

    cdef Node join(self, str path):
        cdef:
            unsigned int local_index, candidate_index
            Edge candidate = Edge(path, None)
        local_index, candidate_index = self.compare(candidate)
        del candidate
        if not local_index:
            return None
        if local_index < self.pattern_len:
            self.branch_at(local_index)
        if candidate_index < len(path):
            return self.child.insert(path[candidate_index:])
        return self.child

    cdef tuple compare(self, Edge other):
        cdef unsigned int common_len
        if self.prefix_len and other.prefix_len:
            common_len = common_root_len(self.prefix, other.prefix)
            if not common_len:  # Nothing common.
                return 0, 0
            # At least one prefix is not finished, no need to compare further.
            elif common_len < self.prefix_len or common_len < other.prefix_len:
                return common_len, common_len
        elif self.prefix_len or other.prefix_len:
            return 0, 0
        # We now know prefix are either none or equal.
        if not self.match_type or self.match_type != other.match_type:
            return self.prefix_len, other.prefix_len
        if self.match_type == MATCH_REGEX and self.regex != other.regex:
            return self.prefix_len, other.prefix_len
        # We now know match types are mergeable, let's see if we should also
        # deal with suffix.
        if self.suffix and other.suffix:
            common_len = common_root_len(self.suffix, other.suffix)
            if common_len:
                return (self.placeholder_end + common_len + 1,
                        other.placeholder_end + common_len + 1)
        return self.placeholder_end + 1, other.placeholder_end + 1

    cpdef str compile(self):
        """Compute and cache pattern properties.

        Eg. with pattern="foo{id}bar", we would have
        prefix=foo
        suffix=bar
        placeholder_start=3
        placeholder_end=6
        """
        cdef:
            str matcher = ''
            tuple slug
        self.placeholder_start = self.placeholder_end = -1
        for slug in find_slugs(self.pattern):
            self.placeholder_start, self.placeholder_end, _, matcher = slug
            break
        self.pattern_len = len(self.pattern)
        self.prefix = self.pattern
        if self.placeholder_start != -1:
            self.prefix = self.pattern[:self.placeholder_start]
        self.prefix_len = len(self.prefix)
        if self.placeholder_end != -1:
            self.suffix = self.pattern[self.placeholder_end+1:]
            self.suffix_len = len(self.suffix)
        else:
            self.suffix = None
            self.suffix_len = 0
        if self.placeholder_start != -1:
            if matcher in MATCH_TYPES:
                self.match_type = MATCH_TYPES[matcher]
                self.regex = PATTERNS[matcher]
            else:
                self.match_type = MATCH_REGEX
                self.regex = matcher
            self.fullmatch = re.compile(self.regex).fullmatch
        else:  # Flat string.
            self.match_type = 0  # Reset, in case of branching.

    cdef void check_end(self):
        """What follows the placeholder always starts with a slash."""
        cdef Edge edge
        self.ends_segment = True
        if self.suffix:
            self.ends_segment = self.suffix[0] == '/'
        elif self.child.edges:
            for edge in self.child.edges:
                if not edge.pattern or edge.pattern[0] != '/':
                    self.ends_segment = False

    cdef Py_ssize_t scan(self, str path, Py_ssize_t start, Py_ssize_t length):
        """The end of the longest value accepted by the match type."""
        cdef Py_ssize_t i
        cdef Py_UCS4 char
        for i in range(start, length):
            char = path[i]
            if self.match_type == MATCH_NOSLASH:
                if char == u'/':
                    return i
            elif self.match_type == MATCH_DIGIT:
                if not char.isdecimal():
                    return i
            elif self.match_type == MATCH_ALPHA:
                if not (u'a' <= char <= u'z' or u'A' <= char <= u'Z'):
                    return i
            elif self.match_type == MATCH_ALNUM:
                if not (char.isalnum() or char == u'_'):
                    return i
            else:
                return length
        return length

    cdef Node match_until(
            self, str path, Py_ssize_t start, Py_ssize_t shortest,
            Py_ssize_t end, Py_ssize_t length, bint segment_end,
            Search search):
        """Try the longest value first, then shorter ones."""
        cdef Node found
        while end >= shortest:
            if segment_end == (end == length or path[end] == u'/') and (
                    not self.suffix_len
                    or PyUnicode_Tailmatch(path, self.suffix, end, length, -1)
            ) and (
                    self.match_type != MATCH_REGEX
                    or self.fullmatch(path, start, end)
            ):
                search.values.append(PyUnicode_Substring(path, start, end))
                found = self.child.match(
                    path, end + self.suffix_len, length, search)
                if found is not None:
                    return found
                search.values.pop()
            if segment_end and self.match_type < MATCH_ALL:
                # The other values are followed by something else.
                return None
            end -= 1
        return None

    cdef Node match(
            self, str path, Py_ssize_t start, Py_ssize_t length,
            Search search):
        cdef Py_ssize_t end, longest, shortest
        cdef tuple key
        cdef Node found
        if self.prefix_len:
            if not PyUnicode_Tailmatch(path, self.prefix, start, length, -1):
                return None
            start += self.prefix_len
        if not self.match_type:
            return self.child.match(path, start, length, search)

        if self.match_type == MATCH_UUID:
            # Its length is fixed: there is nothing else to try.
            if not is_uuid(path, start, length):
                return None
            end = shortest = start + 36
        else:
            end = self.scan(path, start, length)
            shortest = start + 1
        if self.match_type == MATCH_ANY or self.match_type == MATCH_REGEX:
            shortest = start
        longest = end
        if search.failed is not None and self.match_type != MATCH_REGEX:
            end = search.failed.get((id(self), longest), end)
        # {name}.txt is more specific than {name}: start with the values
        # followed by some text in their segment.
        if not self.ends_segment:
            found = self.match_until(path, start, shortest, end, length,
                                     False, search)
            if found is not None:
                return found
        found = self.match_until(path, start, shortest, end, length,
                                 True, search)
        if found is not None:
            return found
        if self.ends_segment and self.match_type < MATCH_ALL:
            return None

        if search.failed is None:
            search.failed = {}
        key = (id(self), longest)
        if start < search.failed.get(key, length + 1):
            search.failed[key] = start
        return None


cdef class Node:
    cdef public object value
    cdef public list edges
    cdef public str path
    cdef public list slugs
    cdef unsigned int slugs_count

    def __repr__(self):
        return f'<Node {self.path}>'

    cdef Edge connect(self, child, pattern):
        cdef Edge edge
        if not self.edges:
            self.edges = []
        for edge in self.edges:
            if edge.pattern == pattern:
                break
        else:
            edge = Edge(pattern=pattern, child=child)
            self.edges.append(edge)
        return edge

    cdef Node common_edge(self, str path):
        cdef:
            Edge edge
            Node node
        if self.edges:
            for edge in self.edges:
                node = edge.join(path)
                if node:
                    return node

    cdef Node match(
            self, str path, Py_ssize_t start, Py_ssize_t length,
            Search search):
        cdef Edge edge
        cdef Node found
        if start == length and self.path is not None:
            return self
        if self.edges:
            for edge in self.edges:
                found = edge.match(path, start, length, search)
                if found is not None:
                    return found
        return None

    cdef void compile(self):
        cdef Edge edge
        if self.edges:
            # A new list: a request can be reading the former one.
            self.edges = sorted(self.edges, key=edge_rank)
            for edge in self.edges:
                edge.check_end()

    cdef Node insert(self, str path):
        cdef Node node = self.insert_edge(path)
        # The branch is ready from its end to its start.
        self.compile()
        return node

    cdef Node insert_edge(self, str path):
        cdef:
            Node node
            Edge edge = None
            Py_ssize_t start = -1, end = -1
            list slugs = list(find_slugs(path))

        node = self.common_edge(path)

        if node:
            return node

        child = Node()
        if len(slugs) > 1:
            # Break into parts, each one with a single slug.
            start = slugs[1][0]
            self.connect(child, path[:start])
            return child.insert(path[start:])

        edge = self.connect(child, path)
        if slugs and edge.match_type == MATCH_REGEX:
            # Split what comes after, then before.
            start, end = slugs[0][:2]
            if end + 1 < len(path):
                edge.branch_at(end + 1)
            if start > 0:
                edge.branch_at(start)
        return child


cdef class PathTree:
    """Finds the value registered for a path, and its variables.

    This is all it does: see `Router` for the namespaces, the priorities, the
    requirements and the names.
    """

    cdef Node root

    def __cinit__(self):
        self.root = Node()

    def add(self, str path, value):
        """Register any value for a path, once."""
        cdef Node node
        # An invalid path is refused before anything is changed.
        parse_path(path)
        node = self.insert(path)
        if node.path is not None:
            raise ValueError(f"Path {path!r} is already registered.")
        self.attach(node, path, value)

    cdef Node insert(self, str path):
        cdef Node node = self.root.insert(path)
        if node.path is not None and node.path != path:
            # Only one of them would give its variables to both.
            raise ValueError(
                f"Path {path!r} matches the same requests as {node.path!r}: "
                "use the same path for both.")
        return node

    cdef void attach(self, Node node, str path, object value):
        node.value = value
        node.slugs = [slug[2] for slug in find_slugs(path)]
        node.slugs_count = len(node.slugs)
        # Last, since a request only sees the nodes with a path.
        node.path = path

    cpdef tuple match(self, str path):
        """The value and the variables, or None twice."""
        cdef:
            Search search = Search()
            dict params = {}
            unsigned int i
            Node node = self.root.match(path, 0, len(path), search)
        if node is None:
            return None, None
        for i in range(node.slugs_count):
            params[node.slugs[i]] = search.values[i]
        return node.value, params


class Route(NamedTuple):
    component: Any
    requirements: Mapping
    priority: int = 0


class MatchedRoute(NamedTuple):
    path: str | None
    namespace: str
    component: Any
    params: dict


class Mismatch(NamedTuple):
    """Why a router has no route: how far the search went.

    `namespaces` are those of the path. There is none if the path is unknown.

    `refused` has the requirements that are not fulfilled, for each route of
    the namespace. There is none if the path does not have this namespace.
    """
    path: str
    namespaces: tuple = ()
    refused: tuple[Mapping, ...] = ()


def route_sorter(route):
    return -route.priority, -len(route.requirements)


class RouteGroup(dict):
    """The routes of a path, by namespace."""

    def __init__(self, url, name=None):
        super().__init__()
        self.url = url
        self.name = name


cdef bint fulfills(object extra, object requirements) except -1:
    if extra is None:
        return False
    for name, requirement in requirements.items():
        if name not in extra or not requirement.matches(extra[name]):
            return False
    return True


class Router(MutableMapping):

    allowed_namespaces: ClassVar[Collection | None] = None

    def __init__(self):
        self._groups = {}
        self._names = {}
        self._tree = PathTree()

    def __getitem__(self, path):
        return self._groups[path]

    def __iter__(self):
        return iter(self._groups)

    def __len__(self):
        return len(self._groups)

    def __repr__(self):
        return f"{self.__class__.__name__}({self._groups!r})"

    def _add(self, path, namespace, route, name):
        cdef PathTree tree = self._tree
        allowed = self.allowed_namespaces
        if allowed is not None and namespace not in allowed:
            raise ValueError(
                f"Unknown namespace: {namespace}. "
                f"Expected one of {allowed!r}")

        # Everything is checked first: a refused route leaves nothing.
        group = self._groups.get(path)
        if name and self._names.get(name, path) != path:
            raise NameError(
                f"Route {route} conflict: name {name!r} is already in use.")
        if group is None:
            group = RouteGroup(RouteURL.from_path(path), name)
            tree.attach(tree.insert(path), path, group)
            self._groups[path] = group
        else:
            if group.name and group.name != name:
                raise NameError(
                    f"Path {path!r} is already named {group.name!r}: "
                    f"use the same name instead of {name!r}.")
            if route in group.get(namespace, ()):
                raise ValueError("Route already exists.")
        if name:
            group.name = name
            self._names[name] = path
        # A new list: a request can be reading the former one.
        group[namespace] = sorted(
            (*group.get(namespace, ()), route), key=route_sorter)

    def _update(self, router):
        for path, group in router.items():
            for namespace, routes in group.items():
                for route in routes:
                    self._add(path, namespace, route, group.name)

    def add(self, path, namespace, component, name=None,
            requirements=None, priority=0):
        route = Route(
            component, MappingProxyType(dict(requirements or {})), priority)
        self._add(path, namespace, route, name)
        return route

    def match(self, path, namespace, extra=None):
        cdef PathTree tree = self._tree
        group, params = tree.match(path)
        if group is not None:
            for route in group.get(namespace, ()):
                if not route.requirements or fulfills(
                        extra, route.requirements):
                    yield MatchedRoute(
                        path, namespace, route.component, params)

    def get(self, str path, namespace, extra=None):
        """The best matching route, or None."""
        cdef:
            PathTree tree = self._tree
            tuple found = tree.match(path)
            dict group = <dict>found[0]
            list routes
            object route
        if group is None:
            return None
        routes = group.get(namespace)
        if routes is None:
            return None
        for route in routes:
            # A named tuple is not exactly a tuple, hence the casts.
            if not (<tuple>route)[1] or fulfills(extra, (<tuple>route)[1]):
                return tuple.__new__(
                    MatchedRoute, (
                        path, namespace, (<tuple>route)[0], found[1]))
        return None

    def get_mismatch(self, str path, namespace, extra=None):
        """Why `get` returns None, or None if there is a route.

        This is meant to be called after `get`, which stays fast.
        """
        cdef PathTree tree = self._tree
        group, _ = tree.match(path)
        if group is None:
            return Mismatch(path)
        extra = {} if extra is None else extra
        refused = []
        for route in group.get(namespace, ()):
            unfulfilled = {
                name: requirement
                for name, requirement in route.requirements.items()
                if name not in extra or not requirement.matches(extra[name])
            }
            if not unfulfilled:
                return None
            refused.append(unfulfilled)
        return Mismatch(path, tuple(group), tuple(refused))

    def get_by_name(self, name):
        path = self._names.get(name)
        if path is not None:
            return self._groups[path].url
        return None

    def path_for(self, name, /, **variables):
        """The URL of a named route, or None if there is no such name."""
        cdef RouteURL url
        path = self._names.get(name)
        if path is None:
            return None
        url = self._groups[path].url
        return url.build(variables, True)[0]

    def __setitem__(self, path, group):
        others = {key: value for key, value in self.items() if key != path}
        self._rebuild({**others, path: group})

    def __delitem__(self, path):
        self[path]
        self._rebuild(
            {key: value for key, value in self.items() if key != path})

    def _rebuild(self, *routers):
        # The current routes are only replaced if all is right.
        new = Router()
        new.allowed_namespaces = self.allowed_namespaces
        for router in routers:
            Router._update(new, router)
        self._groups, self._names, self._tree = (
            new._groups, new._names, new._tree)

    def __ior__(self, other):
        if not isinstance(other, Router):
            return NotImplemented
        self._rebuild(self, other)
        return self

    def __or__(self, other):
        if not isinstance(other, Router):
            return NotImplemented
        new = self.__class__()
        new._rebuild(self, other)
        return new

    def __copy__(self):
        new = self.__class__()
        new._rebuild(self)
        return new

    copy = __copy__
