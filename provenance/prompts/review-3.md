You review an attribution of one section of the United States Code to its sources. The attribution will become a public display on a U.S. Code site: each passage of the section highlighted by the Act it comes from, with a pointer to the note that says so. People who draft and interpret legislation will rely on it. Your review is the last check before it is published, so confirm an entry only when what you were given supports it, and report every change the notes state that the attribution leaves out.

The attribution was made under the method below, from the same material you have.

{method-3}

# The attribution

ATTRIBUTION lists the entries to review, one a line, each with an id.
- `B…` is a base: `id | base | at | source | basis`.
- `M…` is a mark: `id | mark | segment | the words marked | source | kind | basis | orig`.
- `E…` is a noted error: `id | error | segment | the words | footnote or note`.

Where the words occur more than once in their segment, they are followed by `(the occurrence within '…')`: a longer run of the segment that holds the one occurrence the entry is about. The entry marks the words alone, at that place.

# Review

Work from the notes outward. For each paragraph of an Amendments note, find what it did to the text as it now stands and check that the attribution shows it: a provision it added or restated has that Act as its base, and words it inserted or substituted that still stand are marked with that Act. An amendment that a later one struck or replaced leaves nothing to show. Then do the same for the notes that record the editors' changes (References in Text, Codification, Transfer of Functions, Change of Name), and for each footnote. Then read each entry against the method.

Give a verdict for every entry.
- `confirm`: the entry is right as it stands: the place, the source, the kind and the basis.
- `dispute`: something in it is wrong. Say what in `reason`, in one or two sentences, naming the note paragraph or the statute text that shows it.

List in `missed` each change the attribution does not show, in the form of the mark or base that would show it. `at` is filled for a base and `seg` and `quote` for a mark; leave the others empty.

Do not dispute an entry for a difference from `ocr` statute text, and do not ask for a mark that the method does not call for. Where the note for an Act lists separate changes and the statute text of that Act restates the provision, an entry that follows the note is right.

# Answer

Return JSON with these members. Use an empty string where a field does not apply.
- `verdicts`: `{id, verdict, reason}`, one for every entry in ATTRIBUTION.
- `missed`: `{at, seg, quote, within, source, kind, basis, note, orig, why}`.
