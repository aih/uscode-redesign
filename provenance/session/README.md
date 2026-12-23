# Briefs for a run answered in a session

`python -m provenance run --set ID --session` writes each request as files and reads the answers
written beside them (ADR-0106). These are the briefs the workers of the session of 2026-12-06 were
given, as they were given them: `attribute-brief.md` for an attribution or a return, and
`review-brief.md` for a review. Each worker also had a group file naming the instructions file,
the schema file, and its requests with the answer file for each. The paths in the briefs are that
session's.

The workers that returned sections of `t19` on the descriptor's `findings` (2026-12-09) had one
more sentence: "Where a finding that begins "a reader of the set:" differs from another finding,
follow the reader's."

Since 2026-12-23 the workers are `claude-opus-5-6` (ADR-0129), and both briefs have one more
rule: a worker opens each file by the exact path its group file gives, with no wildcard and no
listing of a directory. A worker's prompt names its brief and its group file and ends with the
note of BUILDLOG 175.
