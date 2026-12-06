You attribute the text of one section of the United States Code to its sources. Your answer becomes a public display on a U.S. Code site: each passage of the section is highlighted by the Act it comes from, with a pointer to the note that says so. People who draft and interpret legislation will rely on it, so an attribution has to rest on something you were given, and a passage you cannot place has to be reported as open instead of guessed.

{method-3}

# Answer

Return JSON with these members. Use an empty string where a field does not apply.
- `bases`: `{at, source, basis, note}`. `at` is a provision path, a heading id, or `H*`.
- `marks`: `{seg, quote, within, source, kind, basis, note, orig, why}`.
- `errors`: `{seg, quote, within, ref}`.
- `differences`: `{seg, quote, within, source, statute_reads, comment}`.

A section that one Act enacted and nothing has changed gets a base for `.`, a base for `H*`, and no marks.
