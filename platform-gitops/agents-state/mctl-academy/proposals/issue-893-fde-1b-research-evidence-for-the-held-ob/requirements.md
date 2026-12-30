# FDE-1b: evidence research record for held objectives in domain-1, domain-5 and domain-8

## Context
`forward-deployed-ai-engineer` has 10 held objectives that no allowlisted page documents. Issue #893 asks for research only: for each candidate source record owner, licence, retention, review and coverage, and look at applied workflow evidence, document OCR/routing/provenance/confidence, and permission-aware retrieval. Candidate hosts C1-C6 and their HTTP results are already in `docs/content/forward-deployed-ai-engineer-coverage.md`.

The deliverable is a reviewed research record. It admits no source, changes no allowlist, captures nothing, authors no question and deploys nothing. Held objectives stay unavailable, and FDE-2 stays incomplete while a domain is held.

## User stories
- AS the owner I WANT a per-source evidence record SO THAT I can decide each allowlist PR separately.
- AS a content author I WANT to know which held objectives have a viable source SO THAT FDE-2 batches 4-5 are not padded.
- AS a reviewer I WANT licence and retention findings tied to checkable URLs SO THAT approval is not based on assumptions.

## Acceptance criteria (EARS)
- WHEN a candidate source is researched THE SYSTEM SHALL record owner, licence (with the licence text URL), retention fit under `SOURCES.md`, review status and the objectives it would cover.
- WHEN a candidate is only HTML THE SYSTEM SHALL record the capture-fit risk (navigation chrome in the hash) and whether a `.md` twin or `llms.txt` exists.
- WHEN no candidate exists for an objective THE SYSTEM SHALL state that and keep it held, inventing no evidence.
- WHEN applied workflow evidence, document OCR/routing/provenance/confidence or permission-aware retrieval is researched THE SYSTEM SHALL map findings to specific held objectives, or record that no allowlist-eligible source covers them.
- IF a licence or term cannot be confirmed from a primary page THEN THE SYSTEM SHALL mark it "unverified" rather than assert it.
- WHILE this item is open THE SYSTEM SHALL NOT modify `SOURCES.md`, `ALLOWED_SOURCES` in `scripts/lib/content-model.mjs`, `content/sources/`, `content/capture-manifest.yaml` or any question file.
- WHEN the record is merged THE SYSTEM SHALL leave `content/coverage/forward-deployed-ai-engineer.yaml` held entries unchanged and `npm run lint:content` passing.
- WHEN the owner wants a host admitted THE SYSTEM SHALL require a separate allowlist PR with retention review and owner approval.

## Out of scope
- Any capture, allowlist change, authored question, source record, deployment or source admission.
- Changing objective status from held to open.
- FDE-2 authoring, FDE-3, FDE-4.

## Open questions
- The issue names "permission-aware retrieval", but in the plan `fde-permission-aware-retrieval` is domain-3 and not in D1/D5/D8. Assumed: research it as a cross-cutting topic and report it, without editing the domain mapping.
- Held objectives actually in D1/D5/D8 per the plan: domain-1 `fde-success-criteria`, `fde-approach-selection`, `fde-discovery-constraints`; domain-5 `fde-eval-regression`, `fde-human-review`; domain-8 `fde-adoption-measurement`. Owner to confirm this is the intended set.
- Who is the owner approver for licence determinations (ShareAlike C2, believed NC-ND C5)? Assumed the repo maintainer.
- Where the record lives: assumed an extension of the coverage doc plus a new `docs/content/fde-1b-evidence-research.md`.
