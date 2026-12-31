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

For the sections asked in parts (ADR-0132, 2026-12-23) each worker had one request, and the group
file's check line for a part ends `--part N --words 6000`. The attribution brief says what a
part's faults are and that the ids of a part's note paragraphs have gaps. Both briefs have a
worker make a directory with `mktemp -d` for a scratch file, and the review brief has a reviewer
write its answer file without a script.

Since the build of Title 54 (2026-12-23) a worker's report is short. An attribution worker
replies in at most four lines: the requests answered and the checks that printed `ok`, the
faults that remain, what looks wrong in a packet, the model. A reviewer replies in at most
three: the counts of entries confirmed, disputed and missed, the citations of the sections
with a dispute or a missed change, the model. The check line of both briefs unsets
`LAYERS_ANTHROPIC_API_KEY`.

In the build of Titles 23, 46 and 49 (2026-12-30) each set was audited with
`scripts/layer_audit.py` after it was collected, and its requests went to workers once each flag
had been read (ADR-0142, BUILDLOG 203).
