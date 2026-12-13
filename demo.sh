#!/bin/sh
# A small log with the mixture a real one has, and what the tool says about it.
# Nothing outside a temp directory is touched.
set -u

here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

cat > "$work/app.log" <<'LOG'
2026-12-13T19:00:01.100Z INFO  GET /api/v1/items/4821 200 41ms user=u-8812
2026-12-13T19:00:01.220Z INFO  GET /api/v1/items/4822 200 38ms user=u-8812
2026-12-13T19:00:02.010Z WARN  slow query on orders took 1420ms
2026-12-13T19:00:02.500Z INFO  GET /health/ready 200 2ms
2026-12-13T19:00:03.010Z ERROR upstream 10.0.7.19 timed out after 30s
2026-12-13T19:00:03.250Z INFO  POST /api/v1/orders 201 118ms
2026-12-13T19:00:04.010Z DEBUG cache key=session:f52ddf5d616499c9e25a7605aec6f024 hit=true
2026-12-13T19:00:04.500Z INFO  GET /api/v1/items/4823 200 44ms user=u-4410
2026-12-13T19:00:05.010Z ERROR upstream 10.0.7.19 timed out after 30s
2026-12-13T19:00:05.900Z INFO  POST /api/v1/orders 201 96ms
2026-12-13T19:00:06.010Z WARN  slow query on orders took 2310ms
2026-12-13T19:00:06.400Z INFO  GET /health/ready 200 3ms
2026-12-13T19:00:07.010Z CRIT  shutting down worker 3
LOG

out=$(python3 "$here/log_shapes.py" "$work/app.log")
# The count in the sentence comes from the run, so the demo cannot drift from it.
shapes=$(printf '%s\n' "$out" | sed -n '1s/.*, \([0-9]*\) shape.*/\1/p')
lines=$(printf '%s\n' "$out" | sed -n '1s/^log-shapes: \([0-9]*\) line.*/\1/p')
echo "$lines lines that look like $lines different things happening. They are $shapes."
echo
printf '%s\n' "$out"
echo
echo "Add --examples to see one raw line under each shape."
exit 0
