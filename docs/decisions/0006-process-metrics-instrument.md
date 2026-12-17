# 0006. Process metrics instrument as an on-demand skill with a per-project mode

- **Status:** Accepted (2026-11-27)
- **Date:** 2026-11-27
- **Issue:** #77 (epic #75). Builds on #76 (where actual values are read). Extended by #78 to #81 (estimates, the estimation step, finding classification) and #112 (story points) and read by #82 (extractor); actual values come from #83 (telemetry).
- **Labels:** **[V]** verified locally; **[A]** assumption.
- **Amended by:** 0010 (issue #113, accepted by the owner on 2026-12-07): a role run by another AI is recorded by the
  main agent as that role's invocation, from the validated result, without naming the AI.
- **Amended by:** 0011 (issue #142, accepted on 2026-12-07 under the owner's overnight authorization): records
  vocabulary: `dev-reviewer`, `architect-reviewer`, verdicts of the delivery invocation and `dev_by_main` always
  false.

## Context

The owner wants auditable process data for every task tracked by an issue: how each invocation ended, how the item moved on the board and, in later steps, what each role estimated and which findings were raised. Records go to the issue as append-only comments, with a local file outside the repository as the alternative without remote writes, and public aggregates use only the owner's own projects.

The owner first chose "on by default with an opt-out line". After the reviews of the first implementation, the owner replaced it (2026-11-27) with a **mode chosen per project on first use**: `on`, `local` or `off`, asked once when a project has no mode line, so that client repositories never receive comments without a decision.

The constraint is the always-loaded context ([development.md](../development.md#always-loaded-context-baseline)): `core/instructions.md` and the three rules load in every session for every user, so anything placed there costs context even for projects that turn the instrument off.

## Options considered

- **A. A new always-loaded rule** (`core/rules/process-metrics.md`): simple to reference, but the whole schema and procedure would load in every session, including for projects that turn it off.
- **B. An on-demand skill plus one sentence in the always-loaded files** (chosen): the schema and procedure live in `core/skills/process-metrics/` (`SKILL.md` and a reference read only before writing, checking or publishing records); `core/instructions.md` holds one sentence and `core/rules/git-workflow.md` one bullet covering the issue comments under the delivery authorization.
- **C. Text inside each role definition**: duplicates the format in many files and loads it in every role, against the define-once principle.

## Decision

1. **Format.** Skill `process-metrics`, model-invocable (no `disable-model-invocation`, no Codex policy hiding it), installed for both targets as new managed items: `~/.claude/skills/process-metrics` and `~/.agents/skills/process-metrics`. [`references/records-v1.md`](../../core/skills/process-metrics/references/records-v1.md) is the single source of the `process-metrics v1` schema.
2. **Always-loaded text.** One sentence in `core/instructions.md` (follow the skill on tasks with an issue; the project's instructions choose the mode with `process-metrics: on`, `local` or `off`, and without that line the skill asks the user first; report a missing skill and continue) and one bullet in the Project board section of `core/rules/git-workflow.md` (with the mode `on`, the delivery authorization covers posting the records as new comments in the skill's exact layout on the task's issue only, never editing or deleting earlier ones). Measured with `scripts/context_budget.py`: **+717 bytes (~+179 estimated tokens)** for each target (`claude` 39301 to 40018 bytes, `codex` 39538 to 40255 bytes) [V].
3. **Mode.** Exact lines in the project's instructions loaded every session, with no global or user-level switch: `process-metrics: on` (issue comments), `local` (local file only, never posted) and `off` (no block, no first line, no comment, no file). `off` wins over any other line and `local` over `on`. Without a line, the main agent asks the user once and records the answer in the file the user picks; until then, records go only to its final report, marked "not published". An explicit user restriction in the session wins.
4. **Records.** One flat JSON object per line with closed vocabularies and upper bounds: a `block` header first in every published block (`kind` `planning` or `cycle`, with the cycle number), `invocation` and `transition`. `estimate` (#80), `finding` and `resolution` (#81) are defined but not emitted yet. Only IDs, categories and numbers; the issue is implicit in the location, so no repository name enters a record. Actual time, tokens and cost are never declared by an agent, except a declared `duration_min` when the main agent did the Dev work itself; the only wall-clock times are the `at` of transitions.
5. **Publishing.** At the start of each cycle the main agent fixes the cycle number from the highest header among its own marker comments (comments by other accounts are ignored and never interpreted), the local file and the blocks of the session that were only proposed or reported as not published; a proposed block may be posted once the user approves it in the same session, before any later block, but a proposed or reported block is never pasted in a later session, and a repeated header is a duplicate for readers. It parses and re-serializes every role line, never copying them literally, and posts one comment per cycle end marked `<!-- process-metrics v1 -->`, append-only in normal operation, from a private temporary file outside the repository. Destinations in order: issue comment (mode `on` only), the local file `$PROCESS_METRICS_DIR/<owner>/<repo>/<n>.jsonl` (absolute, not a symlink, outside the repository, directories 0700 and file 0600), the final report marked "not published". Never inside the repository.
6. **Readers.** Cycles come from the headers, never from counting; for a repeated header, a comment block wins over a local block and the earliest comment wins (ties broken by comment ID); for a repeated estimate or finding ID the first wins; rejected lines are counted.
7. **First line.** With the mode `on` or `local`, or not chosen yet, every subagent prompt tied to the issue starts with `issue <repo>#<n> phase=execute` (`phase=estimate` is reserved for #80); it stays local and never enters a record.
8. **Evolution.** A new optional field, vocabulary value or `rec` type keeps `v1`, as does a new required field on a type not emitted yet; making a required field optional, renaming, removing or changing the meaning or type of a field needs `v2` with a new marker. New string fields declare a vocabulary or ID pattern and go through a privacy review.

## Consequences and risks

- With the mode `on`, comments are attributed to the posting GitHub account and show the UTC time of each board move the agent makes (and a declared duration when the main agent did the Dev work itself), visible to anyone who can read the issue, including clients. Mitigation: the mode question on first use, documented modes and deletion ([process-metrics.md](../process-metrics.md)) and the Upgrade note.
- A mode line written only in a Claude-only file is not seen by Codex, and Codex has no personal untracked instruction file; the documentation recommends the root `AGENTS.md` [A: relies on each tool loading the documented files].
- Until the installer is rerun, the always-loaded text names a skill that is not installed; the sentence tells the main agent to report it and continue.
- There is no automatic retention; the user deletes comments or the local file when they choose.
- v1 assumes one posting account per issue. Readers (the #82 extractor) take a list of trusted posting logins from the owner, kept outside the repository; a repeated header from a different trusted login is a conflict to report, not a silent duplicate.
- There is no machine validator for the records yet; the reference examples are parsed by the toolkit's tests, and #82 validates against the reference.
- The benchmark conditions B and C must run without the instrument; the harness removes it from their run `HOME` ([ADR 0001 amendment](0001-benchmark-protocol.md#amendment-toolkit-treatment-for-conditions-b-and-c-96)).

## Out of scope

Changes to the role definitions (#78, #79, #81), the estimation step and the Doing gate (#80), the extractor (#82) and telemetry (#83); #78 to #81 are covered by the amendments below.

## Amendment: finding classification (#81)

- Status: Accepted (owner decision on publishing, 2026-11-28)
- Date: 2026-11-28

### Context

Decision 4 defined `finding` and `resolution` without emitting them. The owner wants each finding of the reviewers and `qa` classified (defect or improvement, test bug, main, alternative, exception or scope) with its resolution, to follow quality as with a human team. `finding` and `resolution` had never been emitted, so new required fields on them stay additive under decision 8 and keep `v1`. Findings of the security and privacy reviewers are sensitive while open: with the mode `on`, every finding's role, kind, severity and classification and its resolution with the rejection reason, open and deferred ones included, become visible to anyone who can read the issue.

### Options considered

- **Publish and document** (chosen by the owner): findings are published like every other record; the first-use question and the documentation warn that every finding's role, kind, severity, classification and resolution with the rejection reason are published, open and deferred ones included, and recommend `local` on public repositories.
- **Keep security and privacy findings local only:** a second destination rule per role, and the public record would undercount defects.
- **A separate `security` field:** severity already signals it, and the field would expose the same information.

### Decision

1. **Records.** `finding` requires `role` (`qa` or a reviewer role), `cycle`, `id`, `kind` (`defect` or `improvement`; `kind` now has a vocabulary per record type), `severity` (`critical`, `high`, `medium`, `low`) and `test_bug`. A test bug (`test_bug` `true`, only from `qa`, always a defect) adds `class`, `evidence`, `root_cause_key` (`RC<n>`), the `criterion` (`AC<n>`; the main agent accepts it omitted only when the issue has no numbered criteria or for a `scope_requirement` caused by a missing criterion) and, with a criterion, exactly one of `criterion_type` (copied from a marked criterion) and `classified_by` `qa`; without one, `classified_by` `qa`. `resolution` requires `id` and `resolution` (`applied`, `deferred`, `rejected`, `open`), with `reason` (`wrong`, `out_of_scope`, `not_worth`) only for `rejected`. Every new field is a closed vocabulary, a boolean or an ID pattern.
2. **Classification guide.** The rules for choosing the values (defect versus improvement with its tie-break, the test bug definition and what is not one, the ordered class tree with the scope subtypes, root cause keys) live in [`references/findings.md`](../../core/skills/process-metrics/references/findings.md), read only by the roles that report findings and by the main agent when it checks them. The always-loaded text and the role definitions do not change (0 bytes of growth).
3. **Labels and resolutions.** Roles label their findings locally (`F1`, `F2`...), the same label in the report and in the line; the main agent renumbers them issue-wide when it publishes and adds a `resolution` for each finding of the cycle (`open` while undecided) and a new one when an earlier decision changes. Only the main agent writes resolutions, only in cycle blocks.
4. **Readers.** A repeated finding id: the lowest cycle wins, then line order. Within a block the first resolution of an id wins; across blocks the highest cycle wins; a resolution without a valid finding in the same or an earlier block, or whose finding line in its own block was invalid, is invalid and counted; a finding without a valid resolution is unresolved. Test bugs count once per distinct root cause key; a key with a new line after its latest resolution was `applied` is a recurrence, counted once per key. Preexisting failures produce no finding.
5. **Earlier findings.** From cycle 2 on, reviewer and `qa` prompts list the role's earlier finding ids with their resolution (for `qa` also the root cause keys); the next free ids and keys come from the same sources as `cycle`. A finding still present is cited, not recorded again; `qa` reuses a key only for a real reopen, after `applied`. A reviewer verdict mismatch is reported, the invocation published as received and the mismatched finding lines dropped. IDs, criteria and keys are bounded to three digits.

### Consequences

- With the mode `on`, every finding's classification and resolution, open and deferred ones included, are public on public repositories; the mitigation is the documented warning and the recommendation of `local`. Combined with the comment attribution, the records could be used to judge people; the documentation says they are not meant for that. Retention is unchanged: no automatic retention, the user decides.
- A decision taken after the last published block is not recorded: `open` in the closing block means undecided at delivery.
- The affected scenarios of a test bug are separate `finding` lines sharing a root cause key, since records hold no arrays.
- Estimates and the planning block are emitted from the estimation step on (see the amendment below).

## Amendment: estimation step (#78, #79, #80)

- Status: Accepted (owner decisions of 2026-11-28)
- Date: 2026-11-28

### Context

The owner wants each executing role to estimate its own part, in active AI minutes, USD equivalent and tokens, from the refined story and before any implementation, so that the actual values can later be compared with the estimates role by role, and wants the board to accept an item in Doing only once the estimates are recorded. Decision 4 defined `estimate` and the planning block without emitting them, so new fields on them stay additive under decision 8 and keep `v1`. A subagent usually cannot start other subagents, so a Dev that "asks" others to estimate needs the main agent to start them.

### Options considered

- **The main agent starts every estimator from a list the Dev returns** (chosen, for the path without a product owner): the Dev estimates in a read-only mode and lists in its report text the roles to ask; the main agent checks the list without rewriting it and starts them, each in a fresh context. With a product owner, the main agent starts them from the package directly.
- **The Dev starts the estimators itself:** not portable, since subagents usually cannot start subagents, and it would mix estimation into the implementation run.
- **The main agent estimates for every role:** contradicts "no role estimates for another" and removes the independence of each estimate.
- **Several planning blocks deduplicated by role:** readers already drop a repeated header as a duplicate; one block per issue, recorded only when complete, keeps them unchanged.
- **A new board status for estimation:** rejected by the owner (Q8); the item stays in To Do.

### Decision

1. **Records.** `estimate` gains the optional `assumption` (`assumes_existing_tests`, `assumes_reuse`, `assumes_checks_blocked`, `assumes_unfamiliar_area`); its `role` is `dev`, `devops`, `qa` or a reviewer role. The new `estimate_blocked` (`role`, `blocked_reason`: `missing_criteria`, `ambiguous_criteria`, `missing_decision`, `missing_context`, `too_large`) appears only in a role's estimation report, never in a published block. The planning header requires `requested_by` (`po` whenever the product owner's package fed the step, also when the main agent holds the Dev role; `dev` otherwise); cycle headers never carry it. A planning block holds only its header and `estimate` lines, an `estimate` appears in no other block and an `estimate_blocked` in no published block; readers count anything else as a rejected line. All new string fields are closed vocabularies.
2. **One planning block per issue**, recorded only when every requested role has an accepted estimate; never a second one, no estimate after it, and no estimate in cycles 2 and later (rework is an overrun). Readers are unchanged for duplicates (a repeated planning header is a duplicate whatever its `requested_by`; the first repeated estimate wins) and derive, without new fields, `unplanned`, `planned_not_run` (`dev` and `devops` count as one Dev unit unless both were estimated), `no_planning` and `estimated_late` (the surviving planning comment created after the earliest `doing` transition; undetermined without one, and not verifiable for the local file); an issue labelled `scope-change` by a trusted posting login leaves the estimate efficiencies.
3. **Package, mode and step** are defined once in [`references/estimation.md`](../../core/skills/process-metrics/references/estimation.md). The `po` and the `analyst` attach the package (criteria marked `[P]`, `[A]` or `[E]`, which the findings guide maps to `main`, `alternative` and `exception`) only when their prompt has the first line. A role whose prompt starts with `issue <repo>#<n> phase=estimate` works read only, estimates only its part with cycle 1 as the premise and returns exactly one line; the role's Limits still apply; the main agent compares HEAD, the branch, the stash list, a hash of the diff against HEAD and the untracked files with their content hashes around the estimators, rejects any change and never adjusts a number. Each estimate prompt says whether a product owner ran, and only on the path without one does the Dev's role list count. When the main agent holds the Dev role it records the Dev estimate itself first, outside a fresh context; when `devops` holds the Dev role it estimates as `devops`.
4. **Gate (Q7 a, Q8 a, B1).** Only with the mode `on` or `local`: with no mode chosen the question comes first, and without an answer nobody estimates and the report says so. A blocked or missing estimate keeps the item in To Do and sends the story back to refinement, after which every role estimates again; with the user unavailable the work is reported PARTIAL or BLOCKED. An issue the agent creates for the task starts in To Do. Without delivery authorization the planning block is proposed with the delivery, and implementation may start once every estimate was accepted in the session. An explicit user restriction in the session skips the step.
5. **Always-loaded text.** One clause appended to the **Process metrics.** paragraph of `core/instructions.md` (the estimation step runs before the Dev with the mode `on` or `local`) and an extension of the existing `process-metrics` bullet of `core/rules/git-workflow.md` (the authorization covers planning and cycle records; with `on` or `local` a created issue starts in To Do and no item moves to Doing before the planning block is recorded). No new sentence, bullet or status. Measured with `scripts/context_budget.py`: **+240 bytes (~+60 estimated tokens)** for each target (`claude` 40018 to 40258 bytes, `codex` 40255 to 40495 bytes) [V]; the paragraph is 419 bytes.
6. **Role definitions.** One pointer paragraph in each estimator (`dev`, `devops`, `reviewer`, `qa` and the six specialized reviewers; `dev` and `devops` also list the roles to estimate when no product owner ran) and in `po` and `analyst` (the package). The benchmark harness removes these paragraphs from conditions B and C with one exact-count rule per agent ([ADR 0001 amendment](0001-benchmark-protocol.md#amendment-toolkit-treatment-for-conditions-b-and-c-96)).

### Consequences

- With the mode `on`, each role's estimates, `requested_by` and assumptions become visible to anyone who can read the issue; blocked reasons are never published. The first-use question and the documentation say so. A `scope-change` label the user approves is visible in any mode, `local` included.
- Combined with the comment attribution, estimate-versus-actual comparisons could be used to judge people; the documentation says they are not meant for that. Retention is unchanged.
- The read-only check does not cover ignored files or files outside the repository; there the role's read-only instruction and Limits are the control.
- External `v1` readers must accept `requested_by`, `assumption` and `estimate_blocked` before the estimation step posts with the mode `on`.
- `estimated_late` cannot be proven for the local file or for a planning block proposed without delivery authorization.
- Each estimator is an extra subagent run per issue before implementation; documentation-only or trivial changes skip `qa`'s estimate.
- The Codex agent copies change: users rerun the installer.

## Amendment: Doing time from the board (#82)

- Status: Accepted (owner decision of 2026-11-30)
- Date: 2026-11-30

### Context

`estimated_late` compared the planning comment with the `at` of the agent's `doing` transition: two clocks, and one value written by the agent being measured. The issue timeline also has the board's own status changes, with GitHub's time, and the extractor (`process-metrics/`, [decision record 0007](0007-shared-measurement-code.md)) reads them in the same export as the comments.

### Options considered

- **The board's earliest `Doing` event, and the earliest transition only without one** (chosen): does not depend on what the agent writes and removes the clock skew, and still works for an issue whose board events are not available (for example a local file with no exported issue).
- **The transition only:** the previous rule, agent-written and exposed to clock skew.
- **The board only:** would leave every issue without board events undetermined.

### Decision

1. The first move to Doing is the earliest `Doing` event of the project the owner configured; without a configured project, board events count only when every one of the issue names the same project. Only without such an event, the earliest `doing` transition counts (lowest `cycle`, then earliest `at`). A return to Doing or a reopened issue never moves it.
2. A planning comment created in the same second is not late. An edited planning comment no longer proves when its content was written: the result is undetermined and the issue leaves the estimate efficiencies.
3. A `scope-change` label counts by its last event by a trusted login; events by other accounts are ignored, and of an addition and a removal in the same second the addition counts.
4. The record format is unchanged, so it stays `v1`: a reader-rule change without a format change only needs a changelog note.
5. The board is identified by its node id, unique on GitHub, since a project number repeats across owners.

### Consequences

- External `v1` readers that compute `estimated_late` should adopt the rule; with the transition only, an issue can be flagged differently.
- A board whose status is not named `Doing` (or was renamed) has no such event and falls back to the transition. What GitHub keeps of old events after a project or option is deleted or renamed is not verified.

## Amendment: story points (#112)

- Status: Accepted (owner decisions of 2026-12-06)
- Date: 2026-12-06

### Context

The effort `auto` of a phase line (0009, amendment of the same date) needs one size per task. The owner chose story points, planning-poker style, voted in the estimation step: the minutes stay per role and part, and the points measure the whole story's complexity.

### Options considered

- **New `rec` types `points` and `story_points`, only in estimation reports and planning blocks** (chosen): additive, so `v1` stays; the `architect` can vote without becoming an estimable role, and a vote taken again returns only points, so the first-round minutes stay blind.
- **An optional field on `estimate`:** the `architect` has no estimate to carry it, and a second round would repeat or rewrite the estimate.
- **`v2`:** a new marker for an additive change, and every reader updated at once.
- **The median in the second-ai engine:** would make the instrument depend on that engine; `plan` only maps given story points to an effort.

### Decision

1. **Records.** `points` (`role`: an estimator or `architect`; `points` from 1, 2, 3, 5, 8, 13) and `story_points` (`points`, `basis`: `median`, `highest`, `architect`, `upper_middle`), only in a role's estimation report and in a planning block. `estimate_blocked` also accepts `architect`; a story a role would size above 13 is `too_large` and must be split, so the item stays in To Do. The estimable roles and the planned logic are unchanged.
2. **The planning block keeps only the final votes**, one per voter (the second round when the vote was taken again), and at most one `story_points`, written by the main agent (none when a tie could not be broken). Readers keep the first vote per role and accept the first `story_points` only when the votes allow it; any other is a rejected line and the task has no story points, as with a planning block written before this amendment.
3. **Rules, in the estimation guide only.** A vote is wide when the scale positions of the highest and the lowest vote are more than two apart; a wide first round is voted once more, each voter in a new fresh context seeing the first-round votes and the explanations of the extremes, never minutes, USD or tokens; final votes still wide give the highest; otherwise the median; an even count with two different middle values is decided by the `architect` (started once more in a fresh context, with every voter's explanation), or, without it, by the higher of the two (`upper_middle`).
4. **The architect votes.** When it ran, it is started for the estimation step as a voter only, with the estimation pointer of the other estimators, and the benchmark harness removes that pointer too (a toolkit before this amendment, without it, is still accepted).
5. **Independence.** The instrument does not depend on the second-ai engine: the main agent reads the story points from the session, the local file or the earliest planning comment of its own login, and passes them to `plan`.

### Consequences

- With the mode `on`, each voter's points and the task's story points become visible on the issue, as closed integers and vocabularies.
- External `v1` readers must accept `points` and `story_points` before planning blocks with them are posted with the mode `on`; an older reader counts them as rejected lines.
- A vote taken again or a tie broken by the `architect` adds subagent runs before implementation.

## Amendment: public monthly report (#105)

- Status: Accepted (owner decisions of 2026-12-15)
- Date: 2026-12-15

### Context

The monthly report (#84) is internal: it has aliases, issue numbers, rows with N = 1 and may mix client projects. The owner wants a second document, from the same extraction, that can be published. Public aggregates use only the owner's own projects (context of this record), and the finding classification amendment (#81) refused to keep security and privacy findings out of the totals, since that would undercount defects.

### Options considered

- **Project the computed document** (chosen): filter the loaded dataset to the own projects, build the same language-neutral document, with the trend of the months shown, and pass it through an allow-list of rules, in one new module (`process-metrics/pm_public.py`).
- **Teach each section builder the mode:** the rule would be spread over five modules and a flag.
- **Carry N in every cell:** changes the document model and every builder.
- **Suppress a second term at run time:** decisions that depend on the data reveal what was removed.

### Decision

1. `pm_report.py --public` writes `report-YYYY-MM.public.<language>.md`. A run writes one mode only and checks and replaces only that mode's files.
2. Only issues with `repo_kind` `own` and their rows are computed. The filter is a pure function over the loaded dataset, and one function is the only code that sees both sets. An alias with both kinds stops the public run (`alias_with_two_kinds`).
3. The public document is a projection of the internal document of the own projects, whose trend has only the months with 20 own issues or more, its blocks made by the same rule from those months alone, so that a month below 20 changes neither the blocks nor their order. Every heading, line, table, column, parameter and counter name needs a rule; one without a rule, or a row of the trend of another month, stops the run with nothing written.
4. Never shown: the table of issues, the link counters, the note on aliases, M5, `class_conflict`, `qa_other_defects` (of the issues with QA alone, which can be fewer than 20), the severities of M7, `zero_ratio`, the counters of defect reasons, the per-role `planned_not_run` and `unplanned` counters and the coverage counters other than `cohort` (`canceled`, `no_homologation_date` and `other_month` count the issues of every month). The Flow section is shown, with the note that it is not for evaluating people, which in the public version also names the time outside subagents.
5. A value is shown only when the N it declares is 20 or more; otherwise a fixed marker. M4, M4b, the recurrences and M1 share both N and the maturity of the month. The G-P1 mark appears only in the trend, when both compared rows are shown.
6. The rows of a table exist only when the own issues of their month are 20 or more; then every count of the row is shown.
7. The rows of `security-reviewer` and `privacy-reviewer` never appear, and their records stay in the totals.
8. Every additive relation lies inside one suppression unit, or its detail is not published:
   - M6b, M7 and G-P4 show the row of all roles only;
   - M6 shows the QA row only, and M6b shows N and the share without the counts of findings, since the origins of M6 add up to M6b and M6b minus G-P4 and M7 gives a part alone;
   - the effort tables show no reviewer role, and the effort amounts show no absolute sum, since a published share and a published sum give the total. The share of a role with few issues is still shown, without its absolute value.
9. A table left without rows by a removed role shows the rows of an empty extraction, under the rules of the run.

The relations the rules keep, and one risk kept by the owner's decision (R21):

| # | Relation | Treatment |
| --- | --- | --- |
| R1 | k and N of a fraction | the same cell |
| R2 | M4, M4b, the recurrences and M1 | the same two N and the maturity of the month |
| R3 | The effort shares add up to 100% per series and amount | the same N in every row; the rest is the group of the reviewers |
| R4 | `tokens_total` is the sum of the four kinds of tokens | no absolute sum |
| R5 | A share times the total gives the sum of a role | no absolute sum |
| R6 | Counters that split the cohort; the N of rows that add up to a counter | one condition: the own issues of the month |
| R7 | The roles of M7 add up to the total; the severities add up to all of them | only the total and only all severities |
| R8 | The roles of M6b and of G-P4 add up to the total | only the total |
| R9 | The origins of M6 times N add up to M6b | no `reviewer` and specialized rows; no counts in M6b |
| R10 | M6b minus (G-P4 minus M7 × N) gives the improvements of QA | no counts in M6b |
| R11 | G-P4 (decided and undecided) minus M7 × N gives the improvements of the reviewers together | the same N and series; the group of all reviewers |
| R12 | `counted` is the sum of the numerators of M1 | no defect-reason counters |
| R13 | `zero_ratio` is the sum of the zeros of the rows | no such counter |
| R14 | G-P3: all roles = QA + the others | the row of all roles has a population at least that of QA, so no single term is left unknown beside a published total |
| R15 | The row of the month repeated in the trend | the same N and the same decision |
| R16 | The G-P1 mark depends on the month before | only with both rows shown |
| R17 | `planned_not_run` and `unplanned` per role | all left out, in the rows of an empty extraction too |
| R18 | The blocks of the trend and their order depend on every month in it | the trend has only the months with 20 own issues or more |
| R19 | `canceled`, `no_homologation_date` and `other_month` count the issues of every month | only `cohort` |
| R20 | A total of the month of the same quantity as a value suppressed below 20, with its population published beside it: `qa_other_defects`, over the issues with QA | left out |
| R21 | `invocations_unpriced` and `invocations_incomplete` count the linked invocations of every issue of the month, estimation runs included, also of issues measured completely or counted under another reason: their population is the month, but when they are few they are a count for one or a few issues, which they do not name | kept, a residual risk |

Not covered: non-linear relations other than R5; bounds from non-negativity, such as a total of zero, which shows that each of its parts is zero (zeros are not suppressed, since that would be a sign of its own); and the comparison of any two publications written from different extractions, of the same month or not, since the trend of each later month repeats the earlier ones: their difference isolates what changed in between, deleted records included.

### Consequences

- The measurement modules and the CSV reader are unchanged. The internal report changes one sentence, which now points to `--public`, and like the public one it now writes both files before either replaces its file.
- A total of a group is the value of the two hidden roles when only they worked in that group. In the efficiencies per role, which leave out only those two roles, the rows of an empty extraction beside values per issue point to them in particular.
- A new table, column, parameter, counter or mark of the internal report needs a public rule before the public mode runs again. Tests guard it, in the structures they generate (a reviewer, a specialized reviewer, the `reviewer` origin, a hidden role, QA, a series or a month below 20): every catalogue key has a rule; changing only the values of a series below N = 20, zero ratios included, keeping the counts and the totals of the month that stay published (`effort_unknown`, `invocations_unpriced`, `invocations_incomplete`, `findings_without_invocation`, the record counters and `zero_estimate`), changes no public byte; what changes with the records of the part below 20 alone is a value of an accepted total (the efficiencies of the issues, the shares of the effort and the rows of all roles of G-P3, M6b, M7 and G-P4), so a published number, block or row that depends on those records alone fails them; and no suppressed or removed integer quantity (counts, the k of k/N, a ratio of per-issue sums times N) that carries those records is a linear combination of the published ones and a constant. They do not cover non-linear relations, bounds from zero, ratios whose value times N is not an integer (R3 is checked on its own), structures they do not generate, or the totals that hold the records of the two hidden roles by this decision.
- Any two publications written from different extractions can be compared: publish a month once, when mature, and never publish a file written after deleting data in place of one already published. After deleting records of a month already published, the trend of every later public file repeats that month without them, or leaves it out once it falls below 20 own issues.
- Revisit when: series are pooled to reach N = 20, the owner excludes the two roles before the computation, or a table adds a relation that crosses suppression units.
