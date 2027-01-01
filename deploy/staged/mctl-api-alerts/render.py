"""Render the suspended Job for review. No cluster access."""
from pathlib import Path
import re
import sys


def render(digest):
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError("expected a sha256 image digest")
    source = Path(__file__).with_name("job.yaml.in").read_text()
    return source.replace("__DIGEST__", digest[7:]).replace("__SUFFIX__", digest[7:19])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python3 render.py sha256:<64 lowercase hex characters>")
    print(render(sys.argv[1]), end="")
