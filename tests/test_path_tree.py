import pytest
import re
from autorouting import PathTree


@pytest.fixture
def tree():
    tree = PathTree()
    tree.add("/user/{uid}", "user")
    tree.add("/user/me", "me")
    tree.add("/files/{path:path}", "file")
    return tree


@pytest.mark.parametrize("path, value, variables", (
    ("/user/me", "me", {}),
    ("/user/melanie", "user", {"uid": "melanie"}),
    ("/files/a/b.txt", "file", {"path": "a/b.txt"}),
    ("/user", None, None),
    ("", None, None),
))
def test_path_tree_match(tree, path, value, variables):
    assert tree.match(path) == (value, variables)


def test_path_tree_any_value():
    tree = PathTree()
    value = {"GET": print}
    tree.add("/", value)
    tree.add("/none", None)
    assert tree.match("/")[0] is value
    # The variables tell that something was found.
    assert tree.match("/none") == (None, {})
    assert tree.match("/unknown") == (None, None)


@pytest.mark.parametrize("path, error", (
    ("/user/{uid}", ValueError),
    ("/user/{name}", ValueError),
    ("/{x}/{x}", NameError),
    ("/{x", ValueError),
    ("/{x:(}", re.error),
))
def test_path_tree_refused_path(tree, path, error):
    with pytest.raises(error):
        tree.add(path, "other")
    assert tree.match("/user/1") == ("user", {"uid": "1"})
    assert tree.match("/1/1") == (None, None)


def test_path_tree_variables_are_not_shared(tree):
    tree.match("/user/1")[1]["uid"] = "changed"
    assert tree.match("/user/1") == ("user", {"uid": "1"})
