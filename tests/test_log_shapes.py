import io
import json
import os
import shutil
import sys
import tempfile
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


if __name__ == "__main__":
    unittest.main()
