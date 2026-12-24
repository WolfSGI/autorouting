# cython: language_level=3
cimport cython
import re
from collections.abc import Iterator
from urllib.parse import quote, urlencode


PATTERNS = {
    "alnum": r"\w+",
    "alpha": "[a-zA-Z]+",
    "any": ".*",
    "digit": r"\d+",
    "path": ".+",
    "string": "[^/]+",
    "uuid": "[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}",
}


def find_slugs(path: str) -> Iterator[tuple[int, int, str, str]]:
    """The start, end, name and matcher of each {name:matcher}."""
    last = 0
    while (start := path.find("{", last)) != -1:
        end = path.find("}", start)
        # The regular expressions can have their own brackets.
        while end != -1 and (
                path.count("{", start, end) != path.count("}", start, end + 1)
        ):
            end = path.find("}", end + 1)
        if end == -1 or path.find("}", last, start) != -1:
            break
        name, _, matcher = path[start + 1:end].partition(":")
        if not name:
            raise ValueError(f"Variable without a name in {path!r}.")
        yield start, end, name, matcher or "string"
        last = end + 1
    if path.find("{", last) != -1 or path.find("}", last) != -1:
        raise ValueError(f"Unbalanced curly brackets in {path!r}.")


# RFC 3986 § 3.3 : these characters don't need to be encoded in a segment.
SEGMENT_SAFE = "!$&'()*+,;=:@"
PATH_SAFE = SEGMENT_SAFE + "/"


def parse_path(
        path: str
) -> tuple[str, dict[str, tuple[str, re.Pattern]]]:
    """/user/{uid:digit} becomes /user/{uid}, with the pattern of uid."""
    url, slugs = "", {}
    last, previous = 0, None
    for start, end, name, matcher in find_slugs(path):
        if name in slugs:
            raise NameError(f'Duplicate variable name in url: {name}.')
        type_ = matcher if matcher in PATTERNS else 'regexp'
        if previous and 'regexp' in (type_, previous) and (
                '/' not in path[last:start]):
            # It could take seconds to refuse a long path.
            raise ValueError(
                f"A regular expression must be the only variable of its "
                f"segment in {path!r}.")
        slugs[name] = (
            type_, re.compile(f'^{PATTERNS.get(matcher, matcher)}$'))
        url += f"{path[last:start]}{{{name}}}"
        last, previous = end + 1, type_
    return url + path[last:], slugs


cdef enum Accepts:
    DIGIT = 1, ALPHA, ALNUM, STRING, UUID, PATH, ANY, REGEXP

ACCEPTS = {
    "digit": DIGIT, "alpha": ALPHA, "alnum": ALNUM,
    "string": STRING, "uuid": UUID, "path": PATH, "any": ANY, "regexp": REGEXP,
}


cdef inline bint is_letter(Py_UCS4 char):
    return u"a" <= char <= u"z" or u"A" <= char <= u"Z"


cdef bint is_uuid(str text, Py_ssize_t start, Py_ssize_t length):
    """Whether there is a UUID from the start, whatever comes next."""
    cdef Py_ssize_t index
    cdef Py_UCS4 char
    if start + 36 > length:
        return False
    for index in range(36):
        char = text[start + index]
        if index == 8 or index == 13 or index == 18 or index == 23:
            if char != u"-":
                return False
        elif not (
                u"0" <= char <= u"9"
                or u"a" <= char <= u"f" or u"A" <= char <= u"F"):
            return False
    return True


cdef inline bint is_url_safe(Py_UCS4 char):
    return is_letter(char) or u"0" <= char <= u"9" or char in (
        u"-", u".", u"_", u"~", u"!", u"$", u"&", u"'", u"(", u")",
        u"*", u"+", u",", u";", u"=", u":", u"@")


@cython.final
cdef class Slug:
    """A variable of a URL, and the flat text before it."""
    cdef str before
    cdef str name
    cdef str type
    cdef object pattern
    cdef Accepts accepts

    cdef str encode(self, object value):
        """Check the value and encode it, in a single pass if it is safe."""
        cdef str text = value if type(value) is str else str(value)
        cdef bint valid = bool(text) or self.accepts == ANY
        cdef bint safe = True
        cdef Py_UCS4 char
        if self.accepts == REGEXP:
            valid = self.pattern.fullmatch(text) is not None
        elif self.accepts == UUID:
            valid = len(text) == 36 and is_uuid(text, 0, 36)
        for char in text:
            if self.accepts == DIGIT:
                valid = valid and char.isdecimal()
            elif self.accepts == ALPHA:
                valid = valid and is_letter(char)
            elif self.accepts == ALNUM:
                valid = valid and (char.isalnum() or char == u"_")
            elif self.accepts == STRING:
                valid = valid and char != u"/"
            elif char == u"\n" and self.accepts != REGEXP:
                valid = False
            if not is_url_safe(char) and not (
                    char == u"/" and self.accepts == PATH):
                safe = False
        if not valid:
            if self.accepts == REGEXP:
                raise ValueError(
                    f"{self.name!r} param does not match pattern "
                    f"{self.pattern!r}.")
            raise ValueError(
                f"Param {self.name!r} of wrong type. "
                f"Expected value of {self.type!r} type.")
        if safe:
            return text
        return quote(
            text, safe=PATH_SAFE if self.accepts == PATH else SEGMENT_SAFE)


cdef class RouteURL:
    """Builds the URLs of a path.

    The path is split once: a flat text, a variable, a flat text...
    """

    def __init__(self, str url, slugs=None):
        cdef Slug slug
        cdef Py_ssize_t last = 0
        self.url = url
        self.slugs = slugs
        self._slugs = []
        for start, end, name, _ in find_slugs(url):
            slug = Slug()
            slug.before = url[last:start]
            slug.name = name
            slug.type, slug.pattern = slugs[name]
            slug.accepts = ACCEPTS[slug.type]
            self._slugs.append(slug)
            last = end + 1
        self._after = url[last:]

    def __repr__(self):
        return f"RouteURL(url={self.url!r}, slugs={self.slugs!r})"

    def __eq__(self, other):
        if not isinstance(other, RouteURL):
            return NotImplemented
        return (self.url, self.slugs) == (other.url, other.slugs)

    __hash__ = None

    @classmethod
    def from_path(cls, str path):
        url, slugs = parse_path(path)
        return cls(url=url, slugs=slugs or None)

    # What is common to `resolve`, `match` and `Router.path_for`.
    cdef tuple build(self, dict variables, bint qstring):
        cdef Slug slug
        cdef list parts = []
        cdef dict unmatched
        for slug in self._slugs:
            if slug.name not in variables:
                raise KeyError(f"Missing URL variable: {slug.name}.")
            parts.append(slug.before)
            parts.append(slug.encode(variables[slug.name]))
        parts.append(self._after)
        path = "".join(parts)
        if len(variables) == len(self._slugs):
            return path, {}
        unmatched = {
            name: value for name, value in variables.items()
            if self.slugs is None or name not in self.slugs}
        if qstring:
            return f"{path}?{urlencode(unmatched, doseq=True)}", {}
        return path, unmatched

    def resolve(self, dict variables, bint qstring=True):
        """The URL, and the variables that are not in it."""
        return self.build(variables, qstring)

    def match(self, **values):
        """The variables of the URL, and the others."""
        self.build(values, False)
        slugs = self.slugs or {}
        return (
            {name: values[name] for name in slugs},
            {name: value for name, value in values.items()
             if name not in slugs})
