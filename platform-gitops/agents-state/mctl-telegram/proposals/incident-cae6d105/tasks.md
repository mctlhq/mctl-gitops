# Tasks: incident-cae6d105

1. [ ] Locate the MctlTelegramToolAvailabilityFastBurn rule and the tool-call error metric definition; determine whether reason="refused" outcomes count as errors.
2. [ ] If they do, exclude reason="refused" (expected refusals such as draft_exists) from the availability error numerator in the SLI and alert rules.
3. [ ] If they do not, make no change and document that the hypothesis was not confirmed.
4. [ ] Verify the edited expression is valid and update docs/slo.md to state that refusals are excluded.
