# App Edit Eval

An executable browser benchmark for iterative changes to a working app. It tests whether a new feature works and whether existing customer state survives the edit.

## The case

1. Book two appointments in a fictional scheduling app.
2. Load a revision that adds rescheduling. Move one appointment and verify the other stays in its original slot.
3. Load another revision that adds cancellation. Cancel the moved appointment, verify the unrelated booking survives a reload, and use the original booking flow again.

The runner keeps the same browser state across revisions, just as a real user would. Two controlled candidates start from the same app. In the planted regression, canceling the selected booking produces a confirmation and also erases the unrelated booking.

| Calibration candidate | Added cancellation | Unrelated booking survives | Required checks | Release verdict |
| --- | --- | --- | --- | --- |
| Reference | Pass | Pass | 13/13 | **SHIP** |
| Planted state loss | Pass | Fail | 12/13 | **HOLD** |

The reports list the expected and observed values for every check. [Reference report](evidence/good.json) · [Planted regression report](evidence/regression.json)

Use [the production rollout plan](docs/production-rollout.md) to take the same question from a local regression test to a randomized experiment.

## Run the benchmark

With Python 3.12 or newer, install the pinned browser automation dependency and its Chromium build:

```sh
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
```

Run both controls from the repo root:

```sh
python benchmark.py
```

The paired run exits zero when the reference ships and the planted regression is held. To write fresh per-check JSON, pass `--output-dir local-results`. The standard command leaves the checked-in evidence alone. To test the benchmark itself, run `python -m unittest discover -s tests -v`.

The benchmark uses synthetic data and browser requests intercepted on a test origin. After setup it needs no external app, model provider, or API keys.

To try a different implementation of this appointment app, copy `fixture/candidate` and preserve the browser interface in [the fixture contract](fixture/contract.json). Run `python benchmark.py --variant good --candidate-dir path/to/your-copy`. That command evaluates the supplied `index.html`, `core.js`, and `variant-good.js` against the same scenario. `--variant regression` selects `variant-regression.js`. An individual run exits `0` for SHIP, `1` for HOLD, or `2` for INVESTIGATE.

## Booking-note regression

A separate browser test checks Alex Yankouski’s example. The 10:00 booking carries the note `Use the side entrance.` through rescheduling and canceling the other booking. The test checks the booking’s ID, time, and exact note after a reload. A planted variant proves the test detects a missing note even when the booking itself survives.

Run the focused tests from the repo root.

```sh
python -m unittest discover -s tests -p test_note_regression.py -v
```

## Release rule

- **SHIP** when all required checks pass.
- **HOLD** when a required user-visible behavior or state invariant fails.
- **INVESTIGATE** when a fixture, browser, or evaluator failure prevents a reliable comparison.

The runner validates a digest of the contract before it opens the browser. Editing the expected outcomes, required checks, or scenario metadata causes INVESTIGATE until a new evaluator contract is explicitly versioned and pinned.

The planted case calibrates the evaluator. This experiment measures whether the harness detects the supplied functional regression. It makes no estimate of real-world failure rates or comparative model performance. The motivating idea is the repeated-edit evaluation gap described in [Lovable’s public LovaBench write-up](https://lovable.dev/blog/the-app-is-the-benchmark).
