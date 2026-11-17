# Product Vision

## Problem

Personal information is fragmented across notes, task applications, browser tabs, chat histories, calendars, files, work systems, and memory.

Traditional task managers know *what* is on a list but usually do not understand:

- why a task matters;
- what it blocks;
- which knowledge is relevant;
- the user's available time or energy;
- the broader project objective;
- what has previously been decided;
- what the user already knows.

Traditional note systems can store knowledge but generally do not actively help execute work.

The Personal Assistant Harness combines these functions.

## Product Identity

The harness is a **personal operating system with an AI interface**.

Hermes provides reasoning and action. The harness provides durable state and context.

## Core Capabilities

### Capture

The user can quickly capture:

- thoughts;
- tasks;
- links;
- notes;
- PDFs;
- screenshots;
- voice/transcripts later;
- research;
- meeting material.

Uncertain items go to an Inbox.

### Organize

The system organizes information around:

- Areas;
- Projects;
- Tasks;
- Goals;
- People;
- Decisions;
- Knowledge;
- Learning topics;
- Events.

### Retrieve

The user can ask natural-language questions that combine:

- structured SQL state;
- lexical search;
- semantic vector similarity;
- graph relationships.

Answers to knowledge questions should include source references.

### Prioritize

The system can recommend what to do next based on:

- deadlines;
- importance;
- project priority;
- dependencies;
- blocking impact;
- age;
- estimated effort;
- available time;
- energy;
- location/context;
- scheduled commitments.

Recommendations are explainable.

### Plan

The assistant can:

- create daily plans;
- break projects into tasks;
- identify missing next actions;
- surface blockers;
- identify waiting items;
- prepare briefings;
- revise plans when circumstances change.

Life Engines are the approved direction for how Areas, projects, and the weekly review evolve. The north star above is unchanged. The functional design and slice plan is `docs/plans/2026-11-12-meer-life-systems.md`. Slice A (engines replace Areas) is merged. Slice B adds the Planning tab and the Life Engine audit. Slice C extends the Sunday 12:00 PM CT review into System Sunday: a weekly Big 3, reflection, topic audit, propose-then-approve note triage, and time-block suggestions that do not write a calendar. Career client work has an Engagements tab, and the machine-monitoring tab is labeled PlatformHealth. See `docs/plans/2026-11-17-engagements-and-platformhealth.md`.

### Execute

Hermes can take controlled actions through MCP tools.

Actions remain auditable.

### Learn

The system tracks learning topics, concepts and supporting material, enabling:

- continuation from prior lessons;
- concept review;
- learning recommendations;
- progress visibility.

## Primary User Experiences

### “What should I do?”

The assistant retrieves current commitments and candidate tasks, computes objective priority factors, applies situational reasoning, and explains the result.

### “What do I know about this?”

The assistant retrieves source material through hybrid search, expands graph relationships, and produces an answer with citations.

### “Move this project forward.”

The assistant examines goals, project status, blockers, decisions, knowledge and tasks; then proposes or performs allowed actions.

### “Capture this.”

The assistant stores input immediately and classifies it later if needed.

## Non-Goals for MVP

The first release is not intended to:

- replace a full enterprise project-management suite;
- autonomously send external communications without approval;
- autonomously perform financial transactions;
- run local LLM inference on the AWS VPS;
- provide native Android or macOS applications;
- ingest every possible external source;
- perfectly construct a knowledge graph from day one.

## Success

The product succeeds when interacting with it feels less like searching several applications and more like consulting an assistant that understands current work, prior decisions, relevant knowledge and available time.
