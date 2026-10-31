# Priority and Planning Engine

## Objective

Make “What should I do next?” an engineered capability rather than a free-form prompt.

## Two-Layer Model

### Layer 1: Deterministic Candidate Score

Candidate factors may include:

- deadline pressure;
- explicit importance;
- project priority;
- task urgency;
- dependency/blocking impact;
- task age;
- waiting duration;
- strategic/goal impact;
- effort;
- context-switch cost;
- manual priority.

Store the factor breakdown.

### Layer 2: Situational Reasoning

Hermes receives:

- top candidate tasks;
- factor breakdown;
- current time;
- available time window;
- energy level if known;
- location/context if known;
- upcoming calendar commitments when integrated;
- relevant blockers/dependencies;
- active focus/project state.

Hermes may adjust ordering and explain why.

## Example

```text
Candidate A
base score: 78
- deadline: +20
- blocking: +18
- project importance: +16
- age: +4
- effort penalty: -5

Candidate B
base score: 74
...

Context:
45 minutes available
medium energy
meeting in 50 minutes
```

Hermes may prefer a 30-minute meeting-preparation task over a 90-minute higher-base-score task.

## Explainability

Every recommendation should answer:

- why now?
- what does it unblock?
- how long is it expected to take?
- why is it ahead of the next candidate?

Do not present fake numerical precision as truth.

## Priority Snapshot

Persist:

- task;
- deterministic score;
- AI adjustment if used;
- final ordering/score;
- factor JSON;
- context snapshot;
- explanation;
- model;
- timestamp.

This supports debugging and learning whether recommendations are useful.

## User Overrides

Manual user choices override recommendations.

Track overrides as signal, not as errors.

Example:

> Skip that today.

The system may record a temporary deprioritization without permanently changing task importance unless instructed.

## Planning

Day planning should:

1. identify fixed commitments;
2. determine usable time blocks;
3. select tasks compatible with time/context;
4. limit context switching;
5. include buffer;
6. prefer tasks that unblock future work;
7. avoid filling every minute.

## Energy / Context

Tasks may declare:

- LOW
- MEDIUM
- HIGH
- DEEP_WORK

Optional contexts:

- desk;
- phone;
- errands;
- work computer;
- home;
- anywhere.

## Project Health

A project should be flagged when:

- active but has no READY/ACTIVE next action;
- blocked for too long;
- target date approaches without sufficient progress;
- all tasks are waiting;
- no activity has occurred within a configurable period.

## Feedback Loop

Collect lightweight feedback:

- accepted recommendation;
- skipped;
- completed;
- reordered;
- estimated vs actual duration.

Use this initially for analytics and heuristic tuning, not autonomous model training.
