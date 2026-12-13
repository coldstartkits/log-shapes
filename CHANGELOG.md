
## v1.0.1 - 2026-12-13

No change to the tool. The headline claim is now a test.

Added:

- A test that writes a 300,000 line log from the same ten kinds of line the README's example shows, runs `log_shapes.py` on it as a command, and checks the table: 300,000 lines, ten shapes, and the exact count for each shape. The README prints that table and says it is a real run; nothing in the suite had ever produced a log of that size, so a rule change that split one shape into thousands would have passed every test and made the first screen wrong. Checked that it has teeth by narrowing the hex rule to 32 characters or more: the run reports 8,894 shapes and the test fails.

- It also bounds the run at 30 seconds. The README says 3.2 seconds on a laptop, and this guards the part a reader relies on, which is that it is seconds and not minutes.

- 23 tests, up from 22.
