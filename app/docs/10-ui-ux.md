# UI / UX

## Platform

Responsive React + TypeScript Progressive Web App.

Targets:

- CachyOS desktop browser/PWA;
- work macOS browser;
- Android Fold browser/PWA.

## Navigation

Primary sections:

- Today
- Inbox
- Tasks
- Projects
- Knowledge
- Assistant
- Learning
- Review
- Settings

## Today

Purpose: answer “What deserves my attention?”

Components:

- current date/context;
- top recommended actions;
- fixed commitments later when calendar integration exists;
- overdue/waiting warnings;
- quick capture;
- project risks;
- resurfaced relevant knowledge.

Each recommendation should show an explanation affordance.

## Inbox

Fast capture and triage.

Views:

- unprocessed;
- suggested task;
- suggested note;
- ambiguous;
- failed import/capture.

Support one-action acceptance of high-confidence suggestions while retaining manual override.

## Tasks

Views:

- Today/Next
- Ready
- Waiting
- Blocked
- Scheduled
- Someday
- Completed

Filtering:

- project;
- area;
- person;
- scope;
- energy;
- duration;
- due date.

## Projects

Project page:

- outcome/success criteria;
- health;
- next action;
- active tasks;
- waiting/blockers;
- decisions;
- related knowledge;
- people;
- recent activity.

## Knowledge

Features:

- hybrid search;
- filters;
- source badges;
- document viewer;
- related entities;
- graph neighborhood later;
- citation/navigation support.

## Assistant

Chat-style conversation with:

- tool activity summaries;
- source citations;
- entity chips/links;
- action confirmations;
- ability to open relevant project/task/document panels.

Do not make the entire product disappear behind chat.

## Foldable UX

### Folded

Prioritize:

- Assistant
- Today
- Quick Capture
- Tasks

### Unfolded

Use two-pane layouts:

```text
+----------------------+--------------------------------+
| Navigation / list    | Detail / Assistant             |
|                      |                                |
| Projects             | project detail                 |
| Tasks                | or chat                        |
| Knowledge            |                                |
+----------------------+--------------------------------+
```

## PWA

MVP requirements:

- installable manifest;
- responsive;
- HTTPS;
- basic offline shell if practical;
- share-target support may be added once browser compatibility is confirmed.

## Visual Principle

Information-dense but calm.

The user should be able to understand:

- what matters;
- why;
- what changed;
- what can be acted on.

Avoid gratuitous AI animation or decorative complexity.

## Current surfaces (2026-10, ADR-010 and ADR-013)

The PWA described above was retired. James uses two visual surfaces, both running the same code
against the same data:

- **Metis dashboard plugin** (Hermes dashboard, tailnet): tabs Daily (default), Today, Tasks,
  Review, Planning, Engagements (Career clients), Memories, About, People, Map, Travel,
  Activity, Knowledge, PlatformHealth, Admin. The machine-monitoring tab id stays `health`; only the label is
  PlatformHealth. Daily = morning priorities snapshot,
  notes, each meeting with an Attended box and its own notes, promote-to-task, digest, On This
  Day, quiz, one thing.
- **Mobile portal** (Android Fold, `https://personal-assistant-vps.tail8bf3d1.ts.net:9121`):
  bottom bar Chat · Metis · Sessions · Files · More. The Metis tab is the dashboard plugin UI
  itself, served by the portal; the other tabs are Hermes features.
