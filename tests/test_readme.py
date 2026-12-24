import pathlib
import re


README = pathlib.Path(__file__).parent.parent / "README.md"


def test_readme_examples():
    # Each example can use what the previous ones define.
    examples = re.findall(
        r"^```python\n(.*?)^```", README.read_text(), re.M | re.S)
    assert examples
    exec("\n".join(examples), {"__name__": "readme"})
