
## v1.0.1 - 2026-12-13

No change to the tool. The headline claim is now a test.

Added:

- A test that writes a 300,000 line log from the same ten kinds of line the README's example shows, runs `log_shapes.py` on it as a command, and checks the table: 300,000 lines, ten shapes, and the exact count for each shape. The README prints that table and says it is a real run; nothing in the suite had ever produced a log of that size, so a rule change that split one shape into thousands would have passed every test and made the first screen wrong. Checked that it has teeth by narrowing the hex rule to 32 characters or more: the run reports 8,894 shapes and the test fails.

- It also bounds the run at 30 seconds. The README says 3.2 seconds on a laptop, and this guards the part a reader relies on, which is that it is seconds and not minutes.

- 23 tests, up from 22.

## v1.0.2 - 2026-12-14

The number of tests on the tests line is now checked.

Added:

- A test that reads the count out of README.md and compares it with the number of tests the suite actually runs. Writing the number down and never checking it is how a page ends up claiming a count the suite has left behind; adding a test now fails until the README says the new number. Teeth checked by adding a throwaway test and watching it fail.

- 24 tests, up from 23.

## v1.0.3 - 2026-12-14

The timing line says what the test can keep true.

Changed:

- The first screen said "3.2 seconds", measured once on one laptop. A test on another machine cannot keep a figure like that true, so the page now says "a few seconds" and the test's bound is fifteen rather than thirty, which is what backs the sentence.

- No other claim changed: the 300,000 lines and the ten shapes are still checked count by count.

24 tests, unchanged.

## v1.0.4 - 2026-12-14

"No dependencies" is now checked rather than stated.

Added:

- Two tests: the repository holds exactly one Python file, and every import in it is in the standard library. A third-party import would only have shown up when someone ran the tool on a machine without that package. The import check skips itself on Python before 3.10, where `sys.stdlib_module_names` does not exist, and CI runs 3.12 as well.

- 26 tests, up from 24.
