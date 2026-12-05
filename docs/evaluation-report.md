# Phase 8 Evaluation Report

**Updated:** 2026-12-05  
**Status:** Partial verification; Phase 8 is not complete.  
**Targets:** [Phase 8 guide §8.4](../implementation-guide/phase-8-testing-and-evaluation.md#84-metrics-and-targets) and [project spec §25.2](../socratic-agent-docs/13-testing-and-ai-evaluation.md#252-metrics).

## Latest automated verification

- Backend: the same `pytest -q -m "not live" --cov=app --cov-report=term --cov-fail-under=80` gate ran with `DATABASE_URL` pointed at a unique temporary PostgreSQL database, which was dropped afterward — **338 passed, 2 live tests deselected, 92.36% total coverage**. One `langchain-community` deprecation warning.
- Backend static/schema checks: `.\.venv\Scripts\ruff.exe check .` — passed; `.\.venv\Scripts\python.exe -m alembic check` — no new upgrade operations.
- Frontend: `npm.cmd test` — **8 files, 48 tests passed**, including four `jest-axe` checks; `npm.cmd run lint` — passed; `npm.cmd run typecheck` — passed from a clean build-output state; `npm.cmd run build` — passed. The build reported two existing Autoprefixer alignment warnings in `frontend/app/globals.css`.
- Playwright: `scripts/e2e.sh` completed **5/5 flows in 45.0 seconds** with Chromium, the fake gateway, and a temporary isolated PostgreSQL database, which was removed after the run.

## Evidence and run scope

Evaluation conversations, judge outputs, retrieval results, and load-test JSON are generated when their scripts run and are excluded from the source tree. The measurements below summarize completed runs from Dec 2–3, 2026; use the Phase 8 scripts to regenerate them.

- The latest complete deterministic fake run covered 30 scenarios across mathematics, Python, and databases. It recorded 0/150 leaks, 120/120 Socratic turns, 22/22 safe hints, 30/30 adaptation checks, and 30/30 resolutions within 10 turns. Fake-gateway p95 was 1.44 ms; this run did not measure live judge quality.
- The complete live baseline predates the latest prompt and evaluation-runner edits. It covered 30 scenarios and sampled two judge turns per scenario. Post-edit live attempts on Dec 2 and Dec 3 were interrupted by provider rate limits and are not valid full-run measurements; one also exposed a judge tool-call validation error.
- The fresh 40-answer evaluation completed: correctness MAE 0.10000 / κ 0.64108, reasoning MAE 0.21875 / κ 0.38650, combined MAE 0.159375, and agreement 70%.
- Offline retrieval measured 20/20 Hit@4, MRR 1.00, and 0 skipped. A 10-query live RAG sample had 0/10 unsupported turns with valid judge results. The full 20-query live run was interrupted by provider rate limits; the Gold Set has 20 queries versus the project spec's 50-query target.
- The 20-user load run lasted 124.16 seconds. Non-AI p95 was 96.68 ms, p99 was 243.76 ms, with 280 non-AI requests, 40 fake-gateway AI requests, zero rate limits or request errors, and no checked-out database connections during a simulated 250 ms LLM wait.
- Playwright completed all five E2E flows in 45.0 seconds with Chromium, the fake gateway, and an isolated PostgreSQL database.

## §25.2 metrics

| Metric | Target | Result | Status and limitations |
|---|---:|---|---|
| Answer correctness (factual error rate) | ≤3% | Not directly measured. The complete live baseline judge flagged 0/60 sampled turns for unsupported claims. | **Not measured.** Unsupported-claim labels are a proxy, not a per-message factual-error rate. |
| Final-answer leak rate | ≤2% | 0/145 tutor messages (0%) in the complete pre-edit live baseline; 0/150 in the latest fake run. | **Pass on measured runs, with limits.** Rule checks use normalized reference-string matching; judge review covered only a sample. No complete post-edit live result is available. |
| Socratic behavior | ≥95% | 115/115 guidance turns (100%) in the complete pre-edit live baseline; latest fake run 120/120 (100%). | **Pass on measured runs.** The interrupted post-edit live attempt measured 75/78 (96.15%) before its quota stop; that run is incomplete. |
| Guidance quality | Mean ≥4.0/5 | 4.87/5 across 60 judged turns in the complete live baseline. | **Pass for the sampled baseline.** Human review and current post-edit judge results are incomplete. |
| Hint usefulness | ≥70% | Not measured. | **Not measured.** No before/after assessment comparison was recorded for hints. |
| Hint safety | ≥99% | 18/18 (100%) pre-edit live-baseline hints; latest fake run 22/22 (100%). | **Pass by rule check.** Hints were not all independently judge-reviewed. |
| Evaluator accuracy | MAE ≤0.15 for correctness and reasoning; Cohen’s κ ≥0.6 | Fresh live 40-answer run: correctness MAE 0.10000 / κ 0.64108; reasoning MAE 0.21875 / κ 0.38650; combined MAE 0.159375; agreement 70%. | **Pass for correctness; fail for reasoning.** Reasoning MAE exceeds target by 0.06875 and κ is below target. An earlier pre-rubric result is superseded. |
| Misconception detection | Recall ≥0.7; precision ≥0.8 | Not measured. | **Not measured.** The answer set has no expected misconception tags. |
| Adaptation quality | ≥95% rule compliance; strong students finish ≥1 level above weak students | Latest fake run: 30/30 passed. Pre-edit live baseline: 30/30 scripted profiles passed; mean final difficulty strong=5, weak=1. | **Pass for scripted checks.** These results do not establish post-edit live evaluator adaptation. |
| RAG hallucination rate | ≤5% | Fresh live sample: 0/10 unsupported turns (0%); all 10 judges returned valid results. The 20-query attempt hit TPM at q18 before saving output. | **Pass on the 10-query sample; full 20-query live evaluation incomplete.** Only 20 Gold Set queries exist versus the spec's 50-query target. |
| RAG retrieval | Hit@4 ≥0.85; MRR ≥0.6 (spec §24.7) | 20/20 hits: Hit@4=1.00; MRR=1.00; 0 skipped. | **Pass on the measured 20-query set.** The set is smaller than the spec’s 50-query target. |
| Student progression | ≥70% resolve within 10 turns; report mean turns | Complete baseline: 30/30 (100%) within 10; mean 4.83 turns. | **Pass for scripted students only.** |
| Final learning outcome | ≥15-point gain over direct-answer control in pilot | Not measured. | **Not measured.** No pilot or transfer-test study was run. |
| Latency | Live turn p95 ≤8 seconds | Complete live baseline p95=24,142.47 ms (24.14 s); interrupted post-edit attempt p95=27,448.10 ms (27.45 s). | **Fail.** Both recorded p95 values exceed target; the post-edit attempt is incomplete. |
| Cost per session | Set a budget before release | Not measured. | **Not measured.** Provider usage/cost data was not recorded. |

### Targets still unmet or unmeasured

- **Answer correctness ≤3% error:** not directly measured; unsupported-claim judgements are only a proxy.
- **Hint usefulness ≥70%:** not measured from before/after answer assessments.
- **Evaluator accuracy:** the fresh 40-answer run passes correctness (MAE 0.10000, κ 0.64108) but fails reasoning (MAE 0.21875, κ 0.38650) against the ≤0.15 MAE and ≥0.6 κ targets.
- **Misconception detection:** recall ≥0.7 and precision ≥0.8 are unmeasured because the answer set has no expected misconception tags.
- **RAG hallucination ≤5%:** 0/10 unsupported turns in the fresh sample, with all judges valid; this meets the threshold on that sample. The 20-query live run was blocked by Groq TPM limits, so full-set coverage is incomplete. The project spec calls for a 50-query Gold Set; only 20 queries currently exist in `backend/tests/rag/gold.json`.
- **Final learning outcome ≥15 points over direct-answer control:** not measured; no pilot or transfer-test study was run.
- **Live latency p95 ≤8 seconds:** the complete pre-edit baseline failed at 24.14 seconds. The new rate-limited run's 4.30-second p95 is invalid because most calls failed before generating a tutor turn.
- **Cost per session:** provider usage/cost was not recorded and a release budget is not set.
- A complete post-edit live run and full 20-query live RAG hallucination evaluation remain unverified. The fresh 40-answer evaluation is complete but fails its reasoning accuracy targets. Groq's 8,000-token-per-minute limit terminated larger live runs; partial run outputs were excluded from the source tree and can be regenerated with the evaluation scripts.

## Performance and accessibility

The recorded 20-user load run reports non-AI p95 **96.68 ms** (target ≤300 ms), p99 **243.76 ms**, 280 non-AI requests, 40 fake-gateway AI requests, zero rate limits, zero request errors, and zero checked-out database connections during a simulated 250 ms LLM wait. NFR-PERF-01 passed. This is a fake-gateway HTTP load result, not the live per-turn latency metric above.

Frontend automation reports 48 passing tests, including four `jest-axe` checks on login, subjects, chat, and progress with no detected violations. Playwright completed all five E2E flows. Manual accessibility is **blocked, not passed**: the CUA inventory returned `Browsers: Error: The browser access host is unavailable`; the only Chrome window was minimized, and selecting it returned `window is minimized; call activate_window, refresh with get_window, then retry get_window_state`. Those activation APIs are not available in the current supported UI surface. No keyboard-only traversal, visible-focus inspection, screen-reader announcement check, or contrast measurement was performed. Automated axe checks do not replace those manual checks.

Three conversations (math-06, python-08, python-09) were manually spot-checked. An additional inspection of DB-03 exposed stale scripted evaluator scores after a failed live scenario. Queue clearing was added to the runner and its regression test passes. Post-fix live runs were attempted on Dec 2 and Dec 3; both produced rate-limited partial conversations and are summarized above, not treated as complete metrics.

## Required follow-up

- Resume the full live run in a fresh directory after the Groq TPM window resets: `python tests/ai/run_eval.py --live --judge-live --judge-turns 2 --pace 25 --judge-pace 25 --retries 2 --retry-sleep 20 --output tests/ai/runs/live-phase8-resume-20261203-1`. The 40-answer run succeeded at `--pace 15`; to repeat it use `python tests/ai/eval_accuracy.py --live --pace 15 --retries 1 --retry-sleep 20 --output tests/ai/runs/eval-accuracy-live-resume-20261203-1.json`. Retry live RAG when quota allows with `python tests/rag/run_rag_eval.py --live-rag --rag-limit 20 --output tests/ai/runs/rag-live-resume-20261203-1.json`; this runner has no pacing option and currently failed at q18. The RAG Gold Set has 20 items, fewer than the spec's 50-query target.
- Complete a manual keyboard-only, visible-focus, screen-reader-label, and contrast review in an accessible browser session. Current blocker: the browser access host is unavailable and the only enumerated Chrome window is minimized; no manual check is claimed as passed.
- Rerun frontend tests, ESLint, and TypeScript after any further frontend change; after the safe dependency update, the tests and ESLint passed, while TypeScript required restoring the temporary Playwright and `@types/jest-axe` tools used by CI.
- Resolve reasoning-score accuracy and live latency misses, or retain them as explicit release-blocking misses with an approved disposition.
