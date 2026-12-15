---
name: observability-review
description: The observability review of a diff - when it applies, the source of its criteria, what to look for in the diff in priority order and the findings to report with the failure that would go unnoticed. Read by the Reviewer in a run of its own, never invoked on its own.
disable-model-invocation: true
---

# Observability review

## When it applies

When the diff adds a service, a job, asynchronous processing or an external integration, changes the configuration of logging, metrics, tracing or alerting, or the acceptance criteria set an operational requirement.

## Sources and boundaries

Read the project's instructions, the rules for the changed areas, the acceptance criteria and the logging, metrics, tracing and alerting conventions the project already follows, then the changed code and configuration and the paths that call it.
The criteria are those of the observability step of the `devops` skill: read that step and judge the diff against it, without restating or widening it. A changed log line or changed error handling alone does not call for this review, and a swallowed error belongs to the `change-review` skill.
Personal data in logs, metrics or traces belongs to the `privacy-review` skill, secrets in signals and their exposure to the `secure-code-review` skill, and the cost of instrumentation on a hot path to the `performance-review` skill; when a finding is mainly about one of them, point to it instead of duplicating it.

## What to evaluate

Start from metadata (`git status`, then `--stat`/`--name-status` of the staged and unstaged diffs, including new files). In priority order, each judged by the observability step of the `devops` skill:

1. The failure paths of what called for this review (the new service, job, asynchronous processing or integration): where each new failure is handled and whether it leaves a signal.
2. The signals the diff emits on those paths: whether they carry what that step asks for to diagnose the failure.
3. Each operational acceptance criterion: the code that emits its signal and the test that proves it.
4. The mechanism: the one the project already uses, or a new one the plan does not call for.
5. Labels and fields of new signals: volume and cardinality that grow with data or users.
6. Alerts and thresholds in the diff: where each value comes from, documented or marked as an assumption.

Each finding needs a concrete scenario: the failure, and what an operator could not detect or diagnose because of the gap. Ask for signals in proportion to the risk of what the diff adds; do not manufacture findings or demand instrumentation the change does not need.

## Limits

A static, read-only review: no access to dashboards, log stores, alerting or any other remote environment, and no command that reaches them. What only a real environment shows (alert delivery, retention, dashboards) is listed as not verified. When the project's conventions or values are unknown, state the assumption you used.

## Output

Findings ordered by severity (critical, high, medium, low), each with: file:line, the scenario (the failure and what goes unnoticed), the impact and the suggested fix.
Without findings: say so and list the review's limitations and the assumptions used.
A static review does not prove that a signal reaches its destination.
