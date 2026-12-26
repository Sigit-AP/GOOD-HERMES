# Agent-skills evaluation evidence

`cases/` contains trigger and behavioral cases; `fixtures/` contains their
inputs. `plugin/` retains plugin evaluation data. Run commands from the
repository root.

## Runtime routing gate

The CI route-intent step requires every positive case to rank its skill first
(`--min-rank1 100`), and treats top-k and negative-owner failures as errors.
The separate description-retrieval gate retains its measured ratchet floor
(`87/112 = 77.67%`, zero negative rank-1 violations); a routing pass does not
establish full description-retrieval parity.

```sh
python scripts/ci/check_agent_skills_evals.py \
  --cases-dir evals/agent-skills/cases \
  --fixtures-dir evals/agent-skills/fixtures \
  --skills-dir skills/agent-skills \
  --extra-skill-dir skills/software-development/test-driven-development \
  --mode route-intent --min-rank1 100
```

## Prepare isolated behavioral workspaces

```sh
python scripts/ci/check_agent_skills_evals.py \
  --cases-dir evals/agent-skills/cases \
  --fixtures-dir evals/agent-skills/fixtures \
  --skills-dir skills/agent-skills \
  --extra-skill-dir skills/software-development/test-driven-development \
  --behavioral-plan --stage-resources \
  --expected-behavioral 42 --expected-expectations 161
```

Choose a temporary directory outside the checkout. The staged plan needs Git.
It copies the selected skill and its local references separately from each
fixture workspace and verifies file hashes. Execution cases receive a local
Git baseline with hooks disabled. Setup patches from `.eval/working-tree.patch`
are applied after the baseline, so a reviewer can see the intended changes.
Dialogue cases skip Git. The plan deletes temporary copies on exit and runs
no model. `scripts/check --only agent-skills-evals-plan` runs this plan.

## Rehearse one case with a local executor fixture

```sh
python scripts/ci/check_agent_skills_evals.py \
  --cases-dir evals/agent-skills/cases \
  --fixture-executor PATH/fixture.py --fixture-skill code-review-and-quality \
  --fixture-eval 2 --fixture-output PATH/private-evidence
```

Use a trusted Python script without network access or child processes; this
mode is not an OS sandbox. It receives the staged `SKILL.md` path as its first
argument, the original prompt (not the rubric) on UTF-8 stdin, and the prepared
workspace as cwd. It runs with a temporary home and a minimal environment.
The fixture must emit native Hermes JSONL. A process deadline, launch failure,
nonzero exit, invalid trace, or archive failure gets a separate receipt with
diagnostics. Only validated, archived executions get a transcript. This mode
rehearses the evidence pipeline; it does not start a live Hermes model or
grade expectations.

## Isolated native behavioral executor (`--native-executor`)

```sh
python scripts/ci/check_agent_skills_evals.py \
  --cases-dir evals/agent-skills/cases \
  --fixtures-dir evals/agent-skills/fixtures \
  --skills-dir skills/agent-skills \
  --extra-skill-dir skills/software-development/test-driven-development \
  --native-executor --native-skill code-review-and-quality --native-eval 2 \
  --native-output PATH/private-evidence \
  --allow-tools file,search \
  --turn-timeout 30 --watchdog-headroom 15
```

Opt-in isolated execution harness for running one case (`--native-skill <name>
--native-eval <id>`) or all 42 behavioral cases (`--native-skill all`) in fresh
temporary `HERMES_HOME` directories outside the checkout:

- **Safety guards (enforced before spawn):** `--yolo` is unconditionally
  refused in both default and `--executor-cmd` argv lists; `--allow-tools`
  defaults to an empty toolset list (comma-separated explicit toolsets only;
  wildcard `*` is refused before spawn) and is written into each temp home's
  `config.yaml` (`platform_toolsets.cli`).
- **Timeouts & custom executor:** `--turn-timeout` (default `30.0`s) bounds
  active turn execution; `--watchdog-headroom` (default `15.0`s, min `1.0`s)
  caps total subprocess wall time. `--executor-cmd` accepts a JSON argv array
  for deterministic offline stubs or custom wrappers (still subject to `--yolo`
  refusal).
- **Five outcome categories & strict record accounting:** every run writes an
  append-only `.execution.json` receipt, and writes a validated `.record.json`
  **only** on `complete` (`0` `.record.json` files on any non-`complete`
  outcome):
  1. `complete`: valid native stream-JSON trace archived to `.record.json`.
  2. `turn-deadline`: process hit `--turn-timeout` (exit 124), recording
     `deadline_outcome` (including `"unconfirmed"` when cancellation was not
     confirmed cleanly).
  3. `timeout`: subprocess exceeded the watchdog deadline (`exit_code: null`).
  4. `start-error` / `exit-error`: spawn failure or non-zero exit code.
  5. `invalid-trace`: malformed or unpaired stream-JSON trace (plus
     `record-error` if writing the validated archive fails).

## Validate a saved behavioral record

```sh
python scripts/ci/agent_skills_graders.py \
  --trace PATH/trace.jsonl \
  --grading PATH/grading.json \
  --case evals/agent-skills/cases/code-review-and-quality.json \
  --eval-id 2
```

The trace may use the source framework's stream-JSON event format:
assistant `message.content` blocks with `type: tool_use` and unique `id`;
user blocks with `type: tool_result` and matching `tool_use_id`; and a final
conversation event with `type: result`, `subtype: success`, `is_error: false`.
Optional `permission_denials` must be an empty list. A tool error may be an
intentional failing test; pairing alone does not establish recovery.

Saved output from `hermes chat --format stream-json` in one-shot mode is
also accepted. It must start with `system/init`, end with a successful
`result` (`exit_code: 0` and no `replay_gap`), and pair all `tool_use` and
`tool_result` events by `tool_call_id` and name. A tool event without a
matching ID is not usable as evidence. Hermes may truncate tool output;
the stream is not a substitute for verifying the underlying artifacts.

The grading JSON contains `expectations` and `summary`. Each expectation has
an integer `id` (1-based within the selected case), string `text`, boolean
`passed`, and nonblank string `evidence`. Every ID must occur exactly once.
The validator restores canonical expectation text by ID. Summary integer
fields `total`, `passed`, `failed` must match the rows; finite numeric
`pass_rate` is recomputed from the verdicts.

Exit codes:

- `0`: the supplied record is structurally valid and all supplied judgments pass.
- `1`: the record is valid but at least one judgment fails.
- `2`: invalid inputs, incomplete trace or inconsistent grading.

This command validates saved evidence. It does not execute Hermes, translate
Hermes transcripts, invoke a model judge or verify every evidence statement.
Some affirmative tool-dependent judgments are rejected when there are no
paired calls; an unrelated paired call still does not prove those judgments.
Do not report its exit code as live behavioral parity.

## Archive evidence and replay a historical rubric

Use a private directory outside the checkout. The input export is a JSON
object with `skill_name`, `skill_text`, `eval` (one original case entry),
`run` (execution metadata), `trace` (the stream-JSON string), and `staged`
(an array of `{path, sha256}` entries). Include `skills/<name>/SKILL.md`
with the SHA-256 of the UTF-8 skill text. Paths use `/`. The command checks
the manifest and trace, then prints the newly created record's path.

```sh
python scripts/ci/agent_skills_graders.py --record PATH/evidence.json
python scripts/ci/agent_skills_graders.py --regrade PATH/run.record.json \
  --rubric PATH/case.json --dry-run
python scripts/ci/agent_skills_graders.py --regrade PATH/run.record.json \
  --rubric PATH/case.json --grading PATH/grading.json
python scripts/ci/agent_skills_graders.py --regrade PATH/run.record.json \
  --rubric PATH/case.json \
  --judge-cmd '["python", "PATH/judge_wrapper.py"]' \
  --judge-model my-judge-v1
```

Replay validates the evidence digest and task identity before grading. Only
`expected_output` and `expectations` may change. A dry run checks
compatibility; supplying `--grading` uses a saved judgment, while supplying
`--judge-cmd` invokes a pluggable semantic judge subprocess
(`SubprocessJudgeAdapter` / `grade_behavioral_expectations` / `grade_record`),
restores canonical expectation text by ID, enforces the tool-dependent judgment
guard, and writes an append-only `.attempt-*.json` file beside the record
(retaining invalid grading diagnostics). `--judge-model` records the judge
label (default `pluggable-judge`). The digest detects changes relative to the
saved hash; it does not authenticate the origin of an export. Traces and raw
judgments can contain sensitive data.

## Existing plugin grading mode

```sh
python scripts/ci/agent_skills_graders.py \
  --transcript PATH/transcript.json --graders-dir PATH/graders
```

This separate mode evaluates supported deterministic plugin graders.
Model-dependent graders remain explicitly skipped. Do not combine its
arguments with saved behavioral record arguments.

## Verification

```sh
bash scripts/run_tests.sh -j 1 \
  tests/ci/test_agent_skills_evals_runner.py \
  tests/ci/test_run_evals_parity_matrix.py \
  tests/ci/test_agent_skills_graders.py \
  tests/agent/test_agent_skills_quality.py
bash scripts/run_tests.sh -j 1 \
  tests/ci/test_behavioral_executor_and_judge.py \
  -k "not test_full_42_case_161_expectation_offline_rehearsal"
```

To run the full 42-case / 161-expectation offline rehearsal locally (excluded
from the fast CI slice above for runtime budget), run
`tests/ci/test_behavioral_executor_and_judge.py` without `-k`. The tests use
synthetic/offline stubs, including malformed records and negative controls;
they establish harness and validator contracts, not live LLM compliance.
