# log-shapes

![tests](https://github.com/coldstartkits/log-shapes/actions/workflows/tests.yml/badge.svg)

Something is wrong in production and the log is 300,000 lines. What is actually in it?

For anyone who opens a log file and does not know where to start. Lines that differ only in a timestamp, an id, an address or a number are the same kind of event, and counting the kinds turns a wall of text into a dozen rows you can reason about.

```
python3 log_shapes.py app.log
```

```
log-shapes: 300,000 lines, 10 shapes

  47,866  <ts> INFO POST /api/v1/orders <n> <n>ms
  46,660  <ts> INFO GET /health/<n> <n> <n>ms user=u-<n>
  46,575  <ts> INFO GET /api/v1/orders/<n> <n> <n>ms user=u-<n>
  46,464  <ts> INFO GET /api/v1/users/<n> <n> <n>ms user=u-<n>
  46,089  <ts> INFO GET /api/v1/items/<n> <n> <n>ms user=u-<n>
  30,173  <ts> WARN slow query on orders took <n>ms
  24,188  <ts> ERROR upstream <ip> timed out after <n>s
   4,534  <ts> DEBUG cache key=session:<hex> hit=false
   4,436  <ts> DEBUG cache key=session:<hex> hit=true
   3,015  <ts> CRIT shutting down worker <n>
```

That output is a real run on a generated 21 MB log: 300,000 lines, ten shapes, a few seconds. The test suite builds a log of that size from the same ten kinds of line and checks the table above, count by count, so a change that splits one shape into two is a failing test rather than a README that quietly stops being true. It reads from stdin when no file is given, so `tail -n 5000 app.log | python3 log_shapes.py` works too.

Exit codes: `0` the report was printed, `2` a file could not be read. `--limit N` (default 20), `--min-count N` to hide the rare ones, `--examples` to print one raw line under each shape, `--json` for machines.

Run `./demo.sh` for a thirteen-line log, with the count in its own sentence taken from the run rather than typed in.

Two limits, on the first screen: it does not understand your log format, only the five patterns below, so two events that differ only in a number become one shape; and that means a field you care about can be hidden by it. `status 200` and `status 500` are the same shape. The tool tells you which kinds of line exist, not what is wrong with them.

## What it replaces

- timestamps: `2026-12-13T19:00:00.123Z`, `2026-12-13 19:00:00`, with or without a zone → `<ts>`
- dates and times on their own → `<date>`, `<time>`
- IPv4 addresses → `<ip>`
- UUIDs → `<uuid>`
- long hex strings and `0x...` pointers → `<hex>`
- numbers, keeping any unit attached: `1420ms` → `<n>ms`, `30s` → `<n>s`, `42` → `<n>`

Everything else is compared as written, and runs of whitespace are collapsed. A number inside a word is left alone, so a version like `v1.2.3` keeps its `v1` prefix.

## What it does not do

- **It does not parse your format.** There are no field names, no severity filter and no timestamps you can sort by. It counts line shapes, which is what you want before you know what you are looking for.
- **Merging is the whole trick and also the trap.** `status 200` and `status 500` collapse into one shape, and so do two errors that differ only in an id. If a field matters, the shape tells you the field exists and you go back with `grep`.
- **It does not order or correlate.** No "what happened just before the error", no time series, no rate per minute.
- **Memory grows with distinct shapes, not with lines.** A log with a million one-off lines is a million shapes and will use the memory that implies; `--limit` trims the report, not the counting.
- **Very long lines are keyed whole.** Two stack traces that differ in one number are one shape, but two that differ in a path are two, and the shape is truncated only for display.

## Free, and no product behind it

This is the whole tool, not a sample of one. There is nothing to buy, no account and no email. It is what we run before reading a log line by line, published under the MIT licence because "what is in this file?" should not need a service.

## Tests

```
python3 -m unittest discover -s tests
```

26 tests. One of them writes a 300,000 line log and runs the tool on it as a command, which is the size of run the first screen promises. The rest cover each replacement rule, the unit that has to survive (`67ms` and `67` stay different shapes), a version number keeping its prefix, whitespace collapsing, blank lines being skipped, several files merged, ordering by count, `--limit` and `--min-count`, stdin, `--examples`, and every exit code.

Requires Python 3.8 or newer. No dependencies, no build step.

## Licence

MIT, see `LICENSE`.
