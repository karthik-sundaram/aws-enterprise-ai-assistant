Read this policy, the first three handoff lines in BACKLOG.md, PROJECT.md, then the requested phase and its capability rows. Prefer the user's explicit phase, otherwise the active link; an unambiguous newly staged brief may select new work. Never choose by highest filename. Inspect affected source and tests before editing.

Use Python 3.12 and uv. Prefer small runnable increments, explicit dependencies, bounded I/O, synthetic fixtures and offline tests. Keep vendor adapters separate from policy. Protect tenant data and credentials from first use. Run uv run ruff check ., uv run ruff format --check . and uv run pytest. For the staged snapshot use uv run project-review --check.

Preserve pasted briefs. Record material chat-approved changes during the task in the owning phase, distinguishing decisions from discussion. Link superseded requirements and keep reasons if known; never infer approval from a diff. Record shared rationale once and cross-link earlier assumptions only when misleading. Only explicit global approval changes PROJECT.md. Leave routine backlog edits to the hook. Do not move the active pointer for incidental earlier work. After merging, check combined evidence and ownership.

Use this template (omit empty sections):

    # Phase NN — Outcome
    ## Approved plan
    Goal, capability IDs, boundaries, constraints and testable acceptance criteria.
    ## Amendments and decisions
    A01 | Approved change | Reason if known | Affected IDs | Supersedes if applicable
    ## Implementation and evidence
    Changes, observed deviations, evidence, remaining gaps and deferred IDs.
    ## Conclusion
    Handoff; link material subsequent revisions here.

Record unknown intent as a deviation; resolve a conflict by correcting code, documenting an explicitly accepted intermediate state or amending the plan. Never relax acceptance retrospectively. In the conclusion put “Request phase close” on its own line to request a full review. Remove that request to commit partial progress honestly. Do not claim completion without evidence for every effective criterion. Inspect generated changes and stage only accepted files; never auto-stage, auto-commit or push.
