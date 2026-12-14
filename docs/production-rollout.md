# From a browser regression to a rollout decision

The local benchmark asks whether a changed app still performs observable workflows. A production experiment asks whether a change to the **builder agent** helps people complete real edits. The browser benchmark earns a candidate a limited rollout. Production measures whether that candidate helps users at scale.

## Make the offline result worth trusting

Build a versioned set of starting apps with existing state. Each case has an edit request, browser checks for the requested change, and an explicit list of behavior that must survive. Include first-time builders, mature projects, failed edits, and a holdout of edit sequences this release has never seen. Keep scenarios that share a starting app in the same split.

Give deterministic checks the final word on observable facts such as whether a booking persists or a workflow completes. Use a calibrated judge for softer criteria such as whether revised labels reflect user intent. Have two people independently label a stratified sample and adjudicate disagreements. Measure how often the judge misses important failures and how often it blocks a valid outcome. Report both by task type with the labeled sample counts.

Run both agent versions from identical snapshots and repeat each chain across multiple runs. Pair the results by starting app and summarize uncertainty at the project level. Inspect the hardest failures as well as aggregate improvement. A severe state-integrity failure independently blocks the rollout.

## Measure the change in production

| Decision | Default for a builder-agent change |
| --- | --- |
| Assignment | Assign by workspace when collaborators or related projects can be exposed to both versions. Persist assignment across turns. Analyze at the assignment unit and check enrollment balance and sample ratio mismatch before interpreting results. |
| Primary outcome | Verified successful edits within a fixed window per eligible edit request. Define eligibility at exposure and keep failures, timeouts and abandonment in the denominator. Treat retries for one request as part of the same task. |
| Guardrails | Existing workflow regressions and serious state loss, p95 time to a working result, retry and revert rates, and model/tool cost per verified successful edit. Monitor missing verification separately by variant. |
| Validation | Audit a sample of machine-verified successes and failures against blinded human reviews. If only a subset can be verified, establish coverage by cohort and variant before interpreting the primary result. |
| Decisions | Set the minimum meaningful lift, tolerable guardrail deltas, monitoring schedule and planned analysis horizon before launch. Pause for confirmed serious state loss. Expand only when the estimated user benefit and guardrails support it. |

## Close the loop with engineering

Use a stable edit ID to join the assigned version, project revision, agent tool spans and post-edit verification. Record which stage failed, the tool outcome, latency, and the scorer version. Store identifiers and structured outcomes by default. Use permitted, redacted records when a failure needs inspection.

When a user reports a regression, pin the starting revision and get a minimal, sanitized replay. Identify the first observable invariant that failed, add it to the regression suite, and verify that the fix preserves both the new feature and the earlier behavior. Keep routine breakage, evaluator failures, and unverified outcomes distinguishable in reporting.

The production design is a proposal. The checked-in benchmark results come from a controlled local app and demonstrate only detection of the documented fixture behavior.
