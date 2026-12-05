# Academy A11: connector distribution and product metrics

## Context

Issue mctlhq/mctl-academy#714 (epic #634, roadmap v1.2 / A11) asks for docs,
SEO/GEO and install guides based on verified client and version capabilities,
public and personal pilot gates, and privacy-safe activation, completion,
return, resume, render and latency metrics with zero mandatory model calls. It
must reuse mctl-academy#683 and mctlhq/.github#349 and must not duplicate
homepage work, submit to a marketplace, export personal data, add analytics or
spend without separate approval, or claim official certification. A11 is
optional. The owner GO of 2026-12-05 allows research, a `proposed` proposal and
independent review only.

Owner decisions of 2026-12-05, recorded on #714: A11-D1..D9 (listed in
`design.md`) and the manifest decision X1. Under X1 the manifest item bound to
#714 is the first slice, tasks 1-5 including 1a, and depends on A2 (#705), A3
(#706) and, externally, #683 (all complete); tasks 6-9 move to the unbound item
`a11-followups`, behind the first slice and A8 (#711). The manifest change is
mctlhq/.github#461; until it is merged, the earlier manifest (all of A11 behind
A8, A2, A3 and #683) is authoritative. None of this approves implementation, a
submission or a registration.

Evidence: mctl-academy `56bcf97607274d3a1e93f1bd09fcb019afd5c7e8`; mctl-gitops
base of this branch; external pages read 2026-12-05 (`design.md`).

## User stories

- AS a prospective learner I WANT install steps that say what was actually seen
  working, in which client and when.
- AS the owner I WANT to know whether the connector is used and works, without
  tracking people.
- AS the owner I WANT to know what a directory listing would require before I
  decide on one.

## Acceptance criteria (EARS)

Guides and discovery
- THE SYSTEM SHALL mark a client capability verified only with a recorded run
  naming client, surface, version (or "not shown"), date and what was observed;
  text, card, in-card call, personal connection and remount are separate
  capabilities.
- WHEN a capability was not observed THE guide SHALL say unverified or not run,
  never unsupported or working.
- THE site guide and the repository matrix SHALL be checked against one
  capability record by a test that fails on drift.
- THE guide SHALL keep anonymous and personal connections distinct, with their
  gates and what each can read.
- Public pages and discovery files SHALL carry no question content,
  certification-keyword targeting, official or affiliation claim, or pass claim
  (`LEGAL.md`).
- THE SYSTEM SHALL change no homepage content delivered by #683 beyond links.
- THE SYSTEM SHALL add `/llms.txt` with public facts only (A11-D6).
- THE SYSTEM SHALL publish privacy and support pages; a terms page SHALL be
  added only if a directory chosen by the owner needs it and the owner approves
  its text (A11-D2). No directory is chosen.

Metrics
- Every metric SHALL state its source, definition, unit, what it cannot show and
  its collection tier: existing data, new aggregate counter, or per-learner
  linkage.
- THE FIRST slice SHALL add no collection, identifier, event, log line, grant or
  PRIVACY change.
- ANY new counter SHALL be separately approved, listed in PRIVACY.md where
  required, and carry only fixed low-cardinality values; no user, session,
  token, client id, argument, answer, IP or user agent.
- ANY new counter SHALL be a periodic in-process aggregate, not one line per
  request: successful requests stay unlogged individually
  (`server/middleware/request-log.mjs`). A per-request event log is a different
  collection and SHALL need its own decision naming retention and correlation
  risk.
- WHILE no MCP answer write exists in a release THE cross-channel resume metric
  SHALL be shown as unavailable, never as zero.
- IF a metric cannot be observed or its source read THEN it SHALL be shown as
  unknown, never zero.
- Server latency and host end-to-end latency SHALL be reported separately;
  render success SHALL come only from observed runs.
- THE SYSTEM SHALL export no personal data and add no third-party analytics or
  paid service.
- CI SHALL check that Academy's server request paths and the web client and MCP
  views need no model call.
- A client capability row older than the staleness age (A11-D8) SHALL be shown
  with its date as not rechecked, not as verified. The age SHALL be evaluated
  when the guide is rendered, by the server and by the client, never only at
  build time.
- A guide SHALL state a connection as verified only when the verified criteria
  of that stage in `design.md` are recorded as met. Activation gates are a
  separate list and SHALL NOT be required of an already activated surface.
- THE verified rule SHALL apply to every published "verified" statement,
  anonymous `/mcp` host rows as well as personal ones. Exempting an already
  published statement would need a change of this requirement; none is made.
- Already published personal "verified" statuses SHALL stay until task 1a
  records the verified criteria; the rule (task 1) SHALL ship only with each
  published status either recorded as met or shown as unverified (A11-D9).
- WHEN a verified criterion says an alert is not firing THE criterion SHALL be
  met only if the rule was observed loaded and the series it evaluates present
  in the observed window; otherwise it SHALL be recorded as unknown, not met.

Distribution
- THE SYSTEM SHALL submit, register or publish to no directory, registry or
  marketplace under this proposal (A11-D1, A11-D3).
- BEFORE any listing is proposed THE owner SHALL have decided on the vendor
  permission request and, if it is wanted, it SHALL have been sent (A11-D7).
  Nothing has been sent.
- A readiness record SHALL list each requirement with source URL, date read,
  state (met, gap, not verified, or not applicable with a recorded reason) and
  owner action. A listing SHALL NOT be proposed unless every row of its column
  is met or justified not applicable.

## Out of scope

Implementing A4-A10; running a pilot; paid promotion; new scopes or tools; new
analytics product; Search Console actions; outreach or permission requests sent
on the owner's behalf.
