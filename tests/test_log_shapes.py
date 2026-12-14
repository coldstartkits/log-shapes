import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout, redirect_stderr

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import log_shapes  # noqa: E402


class ShapeCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, text):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def run_tool(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = log_shapes.main(["log_shapes.py"] + list(args))
        return code, out.getvalue(), err.getvalue()

    def shape(self, line):
        return log_shapes.shape_of(line)


class Normalising(ShapeCase):
    def test_numbers_become_one_shape(self):
        self.assertEqual(self.shape("fetched 12 rows in 45ms"), "fetched <n> rows in <n>ms")
        self.assertEqual(self.shape("fetched 900 rows in 3ms"), "fetched <n> rows in <n>ms")

    def test_a_unit_is_kept_so_durations_stay_distinct(self):
        self.assertEqual(self.shape("took 67ms"), "took <n>ms")
        self.assertEqual(self.shape("took 67"), "took <n>")

    def test_iso_timestamps_with_and_without_zone(self):
        self.assertEqual(self.shape("2026-12-13T19:00:00.123Z hello"), "<ts> hello")
        self.assertEqual(self.shape("2026-12-13T19:00:00+01:00 hello"), "<ts> hello")
        self.assertEqual(self.shape("2026-12-13 19:00:00 hello"), "<ts> hello")

    def test_dates_and_times(self):
        self.assertEqual(self.shape("on 2026-12-13 at 19:00:01"), "on <date> at <time>")

    def test_addresses_and_ids(self):
        self.assertEqual(self.shape("connection to 10.0.4.19 refused"),
                         "connection to <ip> refused")
        self.assertEqual(self.shape("id 3f2b8c1e-1111-2222-3333-444455556666 done"), "id <uuid> done")
        self.assertEqual(self.shape("key=f52ddf5d616499c9e25a7605aec6f024"), "key=<hex>")
        self.assertEqual(self.shape("pointer 0x7f3a2b1c"), "pointer <hex>")

    def test_whitespace_is_collapsed(self):
        self.assertEqual(self.shape("a    b\t c"), "a b c")

    def test_words_containing_digits_are_left_alone(self):
        # v1 has no word boundary before the digit, so the version prefix survives
        self.assertEqual(self.shape("user v1.2.3 logged in"), "user v1.<n> logged in")

    def test_different_messages_stay_different(self):
        self.assertNotEqual(self.shape("cache hit"), self.shape("cache miss"))


class Collecting(ShapeCase):
    def test_lines_are_counted_by_shape(self):
        path = self.write("app.log", "user 1 logged in\nuser 2 logged in\ncache miss\n")
        total, shapes = log_shapes.collect([path])
        self.assertEqual(total, 3)
        self.assertEqual(len(shapes), 2)
        self.assertEqual(shapes["user <n> logged in"]["count"], 2)
        self.assertEqual(shapes["user <n> logged in"]["sample"], "user 1 logged in")

    def test_blank_lines_are_skipped(self):
        path = self.write("app.log", "a\n\n   \nb\n")
        total, shapes = log_shapes.collect([path])
        self.assertEqual(total, 2)
        self.assertEqual(len(shapes), 2)

    def test_several_files_are_merged(self):
        first = self.write("a.log", "one 1\ntwo\n")
        second = self.write("b.log", "one 2\n")
        total, shapes = log_shapes.collect([first, second])
        self.assertEqual(total, 3)
        self.assertEqual(shapes["one <n>"]["count"], 2)

    def test_order_is_by_count_then_shape(self):
        path = self.write("app.log", "rare\ncommon\ncommon\ncommon\n")
        total, shapes = log_shapes.collect([path])
        result = log_shapes.report(total, shapes, 10, 1)
        self.assertEqual([row["shape"] for row in result["rows"]], ["common", "rare"])


class Command(ShapeCase):
    def test_plain_report(self):
        path = self.write("app.log", "user 1 logged in\nuser 2 logged in\n")
        code, out, _ = self.run_tool(path)
        self.assertEqual(code, 0)
        self.assertIn("2 lines, 1 shape", out)
        self.assertIn("user <n> logged in", out)

    def test_examples_show_one_raw_line(self):
        path = self.write("app.log", "user 7 logged in\n")
        code, out, _ = self.run_tool(path, "--examples")
        self.assertIn("user 7 logged in", out)

    def test_limit_caps_the_report(self):
        text = "".join("shape%d\n" % index for index in range(6))
        path = self.write("app.log", text)
        code, out, _ = self.run_tool(path, "--limit", "2")
        listed = [line for line in out.splitlines()
                  if line.startswith("  ") and "shape" in line and any(c.isdigit() for c in line)]
        self.assertEqual(len(listed), 2)
        self.assertIn("below the cut", out)

    def test_min_count_filters_rare_shapes(self):
        path = self.write("app.log", "common\ncommon\nrare\n")
        code, out, _ = self.run_tool(path, "--min-count", "2")
        self.assertIn("common", out)
        self.assertNotIn("rare", out)

    def test_json_has_the_documented_shape(self):
        path = self.write("app.log", "a 1\na 2\nb\n")
        code, out, _ = self.run_tool(path, "--json")
        self.assertEqual(code, 0)
        payload = json.loads(out)
        for key in ("lines", "shapes", "shown", "truncated", "rows"):
            self.assertIn(key, payload)
        self.assertEqual(payload["lines"], 3)
        self.assertEqual(payload["rows"][0]["count"], 2)
        self.assertEqual(payload["rows"][0]["shape"], "a <n>")

    def test_stdin_is_read_when_no_file_is_given(self):
        import io as io_module
        original = sys.stdin
        sys.stdin = io_module.StringIO("from stdin 1\nfrom stdin 2\n")
        try:
            out = io.StringIO()
            with redirect_stdout(out):
                code = log_shapes.main(["log_shapes.py"])
        finally:
            sys.stdin = original
        self.assertEqual(code, 0)
        self.assertIn("2 lines", out.getvalue())
        self.assertIn("from stdin <n>", out.getvalue())

    def test_missing_file_exits_two(self):
        code, _, err = self.run_tool(os.path.join(self.tmp, "nope.log"))
        self.assertEqual(code, 2)
        self.assertIn("no such file", err)

    def test_bad_limit_exits_two(self):
        path = self.write("app.log", "a\n")
        code, _, err = self.run_tool(path, "--limit", "lots")
        self.assertEqual(code, 2)
        self.assertIn("--limit", err)

    def test_unknown_option_exits_two(self):
        code, _, err = self.run_tool("--summarise")
        self.assertEqual(code, 2)
        self.assertIn("unknown option", err)

    def test_help_exits_zero(self):
        code, out, _ = self.run_tool("--help")
        self.assertEqual(code, 0)
        self.assertIn("log-shapes", out)


TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "log_shapes.py")


def stamp(index):
    return "2026-12-13T19:%02d:%02d.%03dZ" % (index % 60, (index * 7) % 60, index % 1000)


def session(index):
    return "%016x" % ((index * 2654435761) % (1 << 64))


class TheHeadlineRun(unittest.TestCase):
    """The README's first screen: 300,000 lines, ten shapes, a few seconds.

    The output block in the README is a real run on a generated log, but no
    test produced a log anywhere near that size, so nothing in the suite would
    have noticed if the shape count drifted or the run started taking minutes.
    This writes a log with the same ten kinds of line in the same proportions
    and runs the tool on it as a command, then compares the table with the one
    the README prints.
    """

    KINDS = [
        (47866, "<ts> INFO POST /api/v1/orders <n> <n>ms",
         lambda i: "%s INFO POST /api/v1/orders %d %dms" % (stamp(i), i, i % 900 + 1)),
        (46660, "<ts> INFO GET /health/<n> <n> <n>ms user=u-<n>",
         lambda i: "%s INFO GET /health/%d %d %dms user=u-%d"
                   % (stamp(i), i % 5, 200, i % 40 + 1, i)),
        (46575, "<ts> INFO GET /api/v1/orders/<n> <n> <n>ms user=u-<n>",
         lambda i: "%s INFO GET /api/v1/orders/%d %d %dms user=u-%d"
                   % (stamp(i), i, 200, i % 90 + 1, i * 3)),
        (46464, "<ts> INFO GET /api/v1/users/<n> <n> <n>ms user=u-<n>",
         lambda i: "%s INFO GET /api/v1/users/%d %d %dms user=u-%d"
                   % (stamp(i), i % 5000, 200, i % 70 + 1, i * 7)),
        (46089, "<ts> INFO GET /api/v1/items/<n> <n> <n>ms user=u-<n>",
         lambda i: "%s INFO GET /api/v1/items/%d %d %dms user=u-%d"
                   % (stamp(i), i % 900, 200, i % 60 + 1, i * 11)),
        (30173, "<ts> WARN slow query on orders took <n>ms",
         lambda i: "%s WARN slow query on orders took %dms" % (stamp(i), 1000 + i % 4000)),
        (24188, "<ts> ERROR upstream <ip> timed out after <n>s",
         lambda i: "%s ERROR upstream 10.%d.%d.%d timed out after %ds"
                   % (stamp(i), i % 256, (i * 3) % 256, (i * 7) % 256, 30 + i % 30)),
        (4534, "<ts> DEBUG cache key=session:<hex> hit=false",
         lambda i: "%s DEBUG cache key=session:%s hit=false" % (stamp(i), session(i))),
        (4436, "<ts> DEBUG cache key=session:<hex> hit=true",
         lambda i: "%s DEBUG cache key=session:%s hit=true" % (stamp(i), session(i + 7))),
        (3015, "<ts> CRIT shutting down worker <n>",
         lambda i: "%s CRIT shutting down worker %d" % (stamp(i), i % 8)),
    ]

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_the_readme_table_on_a_real_run(self):
        path = os.path.join(self.tmp, "app.log")
        with open(path, "w", encoding="utf-8") as handle:
            for count, _, make in self.KINDS:
                for index in range(count):
                    handle.write(make(index) + "\n")

        started = time.monotonic()
        done = subprocess.run([sys.executable, TOOL, path, "--json"],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        elapsed = time.monotonic() - started

        self.assertEqual(done.returncode, 0, done.stderr)
        payload = json.loads(done.stdout)
        self.assertEqual(payload["lines"], 300000)
        self.assertEqual(payload["shapes"], 10)
        got = {row["shape"]: row["count"] for row in payload["rows"]}
        self.assertEqual(got, {shape: count for count, shape, _ in self.KINDS})

        # The README says a few seconds. A precise figure measured on one laptop
        # is not something a test on another machine can keep true, so the bound
        # is what backs the sentence.
        self.assertLess(elapsed, 15.0, "300,000 lines took %.1fs" % elapsed)


def count_tests(suite):
    total = 0
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            total += count_tests(item)
        else:
            total += 1
    return total


class TheReadmeCount(unittest.TestCase):
    """The number of tests in the README has to be the number this suite runs.

    It is the first number a stranger reads on the tests line. Writing it down
    and never checking it is how a page ends up claiming a count the suite has
    left behind; adding a test now fails until the README says the new number.
    """

    def test_the_readme_states_the_number_of_tests_this_suite_runs(self):
        here = os.path.dirname(os.path.abspath(__file__))
        readme = open(os.path.join(here, "..", "README.md"), encoding="utf-8").read()
        claimed = int(re.search(r"(\d+) tests\.", readme).group(1))
        self.assertEqual(count_tests(unittest.defaultTestLoader.discover(here)), claimed)


class TheDependencies(unittest.TestCase):
    """The README says "No dependencies". This checks the sentence.

    A third-party import would only show up when someone ran the tool on a
    machine without that package, which is the worst possible time to find out.
    """

    def test_it_is_one_file(self):
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        modules = sorted(name for name in os.listdir(root) if name.endswith(".py"))
        self.assertEqual(modules, ["log_shapes.py"])

    def test_it_imports_only_the_standard_library(self):
        import ast
        import sys
        if not hasattr(sys, "stdlib_module_names"):
            self.skipTest("sys.stdlib_module_names arrived in Python 3.10")
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        tree = ast.parse(open(os.path.join(root, "log_shapes.py"), encoding="utf-8").read())
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                names.add(node.module.split(".")[0])
        outside = sorted(name for name in names if name not in sys.stdlib_module_names)
        self.assertEqual(outside, [])


if __name__ == "__main__":
    unittest.main()
