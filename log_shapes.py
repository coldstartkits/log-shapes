#!/usr/bin/env python3
"""log-shapes: what is actually in this log file?

Reads a log, replaces the parts that change on every line (timestamps, ids,
addresses, numbers) and counts the distinct shapes that are left. Three
hundred thousand lines usually turn out to be a dozen shapes. Read-only,
standard library only.

    python3 log_shapes.py app.log
    python3 log_shapes.py app.log --limit 10 --examples
    tail -n 5000 app.log | python3 log_shapes.py

Exit codes: 0 the report was printed, 2 a file could not be read.
"""

import json
import re
import sys

OK, ERROR = 0, 2

# Order matters: the specific patterns run before the bare number pattern.
RULES = [
    ("<uuid>", re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
                          r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")),
    ("<ts>", re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?"
                        r"(?:Z|[+-]\d{2}:?\d{2})?")),
    ("<date>", re.compile(r"\b\d{4}-\d{2}-\d{2}\b")),
    ("<time>", re.compile(r"\b\d{1,2}:\d{2}:\d{2}(?:[.,]\d+)?\b")),
    ("<ip>", re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")),
    ("<hex>", re.compile(r"\b0x[0-9a-fA-F]+\b|\b[0-9a-fA-F]{16,}\b")),
    # A number with a unit keeps the unit: "67ms" is a different shape from "67".
    ("<n>", re.compile(r"\b\d+(?:\.\d+)?(?=(?:ms|us|µs|ns|min|s|B|KB|MB|GB|TB|%|px)\b)")),
    ("<n>", re.compile(r"\b\d+(?:\.\d+)?\b")),
]

SHAPE_WIDTH = 150
SAMPLE_WIDTH = 120


def shape_of(line):
    """The line with everything that changes between runs replaced."""
    text = line
    for replacement, pattern in RULES:
        text = pattern.sub(replacement, text)
    return " ".join(text.split())


def read_lines(paths):
    """Yield (source, line) for every line of every file, or stdin."""
    if not paths:
        for line in sys.stdin:
            yield "(stdin)", line.rstrip("\n")
        return
    for path in paths:
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    yield path, line.rstrip("\n")
        except FileNotFoundError:
            raise LogProblem("%s: no such file" % path)
        except OSError as err:
            raise LogProblem("%s: %s" % (path, err))


class LogProblem(Exception):
    """A file could not be read."""


def collect(paths):
    shapes = {}
    total = 0
    for source, line in read_lines(paths):
        if not line.strip():
            continue
        total += 1
        key = shape_of(line)
        entry = shapes.get(key)
        if entry is None:
            shapes[key] = {"shape": key, "count": 1, "sample": line.strip()[:SAMPLE_WIDTH],
                           "source": source}
        else:
            entry["count"] += 1
    return total, shapes


def report(total, shapes, limit, min_count):
    rows = [entry for entry in shapes.values() if entry["count"] >= min_count]
    rows.sort(key=lambda entry: (-entry["count"], entry["shape"]))
    shown = rows[:limit]
    return {
        "lines": total,
        "shapes": len(shapes),
        "shown": len(shown),
        "truncated": len(rows) > len(shown),
        "rows": shown,
    }


def render(result, with_examples):
    out = ["log-shapes: %s line%s, %s shape%s"
           % (format(result["lines"], ","), "" if result["lines"] == 1 else "s",
              format(result["shapes"], ","), "" if result["shapes"] == 1 else "s")]
    if not result["rows"]:
        out.append("")
        out.append("Nothing to report: no line met --min-count.")
        return "\n".join(out)

    out.append("")
    width = max(len(format(row["count"], ",")) for row in result["rows"])
    for row in result["rows"]:
        shape = row["shape"]
        if len(shape) > SHAPE_WIDTH:
            shape = shape[:SHAPE_WIDTH - 3] + "..."
        out.append("  %s  %s" % (format(row["count"], ",").rjust(width), shape))
        if with_examples:
            out.append("  %s  %s" % (" " * width, row["sample"]))
    if result["truncated"]:
        out.append("")
        out.append("  ... and more shapes below the cut; raise --limit or lower --min-count.")
    return "\n".join(out)


def main(argv):
    paths, as_json, limit, min_count, examples = [], False, 20, 1, False
    args = argv[1:]
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--json":
            as_json = True
            i += 1
        elif arg == "--examples":
            examples = True
            i += 1
        elif arg in ("-h", "--help"):
            print(__doc__.strip())
            return OK
        elif arg in ("--limit", "--min-count") and i + 1 < len(args):
            value = args[i + 1]
            if not value.isdigit() or int(value) < 1:
                print("%s needs a whole number of at least 1, got %r" % (arg, value),
                      file=sys.stderr)
                return ERROR
            if arg == "--limit":
                limit = int(value)
            else:
                min_count = int(value)
            i += 2
        elif arg.startswith("-") and arg != "-":
            print("unknown option: %s" % arg, file=sys.stderr)
            return ERROR
        else:
            paths.append(arg)
            i += 1

    try:
        total, shapes = collect(paths)
    except LogProblem as err:
        print("log-shapes: %s" % err, file=sys.stderr)
        return ERROR

    result = report(total, shapes, limit, min_count)
    if as_json:
        print(json.dumps(result, indent=2))
    else:
        print(render(result, examples))
    return OK


if __name__ == "__main__":
    sys.exit(main(sys.argv))
