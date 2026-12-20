"""Process adapter. This file is supplied by the evaluator."""
import argparse
import json
import os
from pathlib import Path
from .service import handle


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("state", type=Path)
    parser.add_argument("request", type=Path)
    parser.add_argument("archive", nargs="?", type=Path)
    parser.add_argument("--cut", choices=("before", "after"))
    args = parser.parse_args()
    req = json.loads(args.request.read_bytes())
    calls = 0
    def staged():
        nonlocal calls
        calls += 1
        if args.cut == "before":
            os._exit(86)
    def events():
        with args.archive.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)
    result = handle(args.state, req, events() if args.archive else None, staged)
    if args.cut == "after":
        os._exit(86)
    # Every fresh success increments the submitted base by exactly one.
    # The grader checks the barrier by actually interrupting fresh writes.
    if calls > 1:
        raise RuntimeError("staged called multiple times")
    print(json.dumps(result, separators=(",", ":"), allow_nan=False))


if __name__ == "__main__":
    main()
