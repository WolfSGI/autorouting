"""Collection of ready-to-use URL requirement matchers.
"""

import fnmatch
import re
from typing import Protocol


class Matcher(Protocol):
    """URL requirement matcher protocol.
    """

    def matches(self, value) -> bool:
        """Test the value against the matching needs and returns a boolean.
        """


class Wildcard(str):
    """Wildcard requirement matcher based on `fnmatch`.
    """
    def __init__(self, pattern: str = ""):
        # Prepared once: it is used at each request.
        self._match = re.compile(fnmatch.translate(self)).match

    def matches(self, value: str) -> bool:
        """Matches the value against a `fnmatch` pattern.
        """
        return self._match(value) is not None
