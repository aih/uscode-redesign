# What you are given

1. TEXT: the section's current text, cut into segments. A segment whose id starts with `S` is running text; one whose id starts with `H` is a heading. Each line is `id | provision | text`, where the provision is a path such as `a/6/A` and `.` is the section itself. Where a section has two provisions with one designation, the second has `~2` after its path (`j~2`). `[^F1]` marks where a footnote is printed.
2. FOOTNOTES: the footnotes the Code prints in the text.
3. SOURCE CREDIT: the Code's list of the Acts that make up the section.
4. SOURCES: the closed list of sources you may name. Each law has an id such as `pl-92-318`. `ed` is the Code's editors.
5. NOTES: the Code's notes on the section. A paragraph has an id such as `N2.1`. Only notes that bear on the origin of the text are given in full.
6. STATUTE TEXT: the text of cited provisions as enacted, where it could be found. Each is labelled `gpo` (GPO's own text) or `ocr` (a machine conversion of a scanned page, which contains conversion errors). A provision of an Act whose text as enacted could not be found is labelled `compiled` where a compilation of the Act has it: the provision as it reads with the later amendments of the Act carried out. A label that ends "the page as printed" is over a whole page of the Statutes at Large on which the provision is printed, with whatever else the page holds.

# Method

Only the current text is attributed. Each passage goes to the Act that enacted its words as they now read.

The source credit and the notes are the authority. The statute text is there to help you find passages and to recognise the editors' changes. Where a note and the statute text disagree about what an Act did, follow the note.

**Base.** Every provision has a base source: the Act that enacted it, or the Act that last restated it in full. Give a base for the section (`.`) and for each provision whose base differs from the provision that contains it. A provision takes its container's base unless you give it one. The base of a provision is always a law. `ed` is a base only for headings.
- The section's base is the Act that enacted the section. In the credit that is the first Act, unless the credit says the section was added by a later one ("as added Pub. L. …"), in which case it is the Act that added it.
- A provision a later Act added ("added subsec. (k)", "added par. (6)") has that Act as its base.
- A provision a later Act restated has the restating Act as its base for all of its words, including words the earlier text also contained. That is the case where the note says the Act amended the provision generally ("amended subsec. (b) generally"), and where no note describes what the Act did to the provision and the statute text restates it ("to read as follows").
- Where the note for an Act lists separate changes to a provision (designated, substituted, inserted, struck out, added), the note governs, although the statute text of that Act says the provision is "amended to read as follows": the provision keeps its base, and each change the note lists that still stands is a mark.

**Marks.** Inside a provision, mark each run of words that comes from a source other than the provision's base.
- `amendment`: words an amending Act inserted or substituted. Mark the new words that stand in the text now, and nothing an amendment struck. If an Act inserted words and a later Act changed some of them, the later Act is the source of the words it supplied. A designator changed by a redesignation ("redesignated par. (3) as (4)") is marked with the redesignating Act. Where a note says an Act substituted one of the Code's words for another ("subchapter" for "chapter"), the new word is that Act's amendment: its source is the Act, its basis is the note, and it has no `orig`, although the Act's own words were "title" for "Act".
- `editorial`: words the Code's editors put in place of the Act's words, or added, with no Act directing it. The source is `ed`. The common cases: "chapter" or "subchapter" where the Act says "title" or "Act"; a date where the Act says "the date of enactment of this Act" or "such date"; "title 26" where the Act names the Internal Revenue Code; a Code section where the Act cites its own section ("section 1682 of this title" for "section 902"); a citation in square brackets after the name of an Act. Give in `orig` the Act's words that the marked words stand in place of, those words and no others, when a note or the statute text shows them.
- `editorial-under-law`: a change the editors made to carry out a law that did not amend the text itself, such as a transfer of functions or a change of name ("Secretary" for "Commissioner"). The source is that law when it is in SOURCES, and `ed` otherwise. Give the Act's words in `orig` when a note shows them.
- `open`: words that do not come from the provision's base and whose source nothing here settles. Say in `why` what is missing. Leave `source` empty.

Mark the smallest run that changed: the words an amendment or the editors supplied, and punctuation only where they supplied the punctuation. Words that the Act and the Code share on either side of a change are not part of the mark. Where a note says an Act substituted "this" for "This", the mark is the letter "t". The smallest run can be part of a word or of a date: where a note says an Act substituted "years" for "year", the mark is "s"; where it says an Act substituted "July 1, 1936" for "March 1, 1936", the mark is "July". Where the Code reads "under this chapter" and the Act reads "under this title", the mark is "chapter" and `orig` is "title", although the note speaks of "this chapter" and "this title": "this" is the Act's word. A citation the editors rewrote is one run: "section 1682 of this title" for "section 902". A word the Code uses in place of a word of the Act is one run too, and is marked whole: where a note says an Act substituted "subchapter" for "chapter", the mark is "subchapter" and not "sub".

**Settled points.** These follow from the rules above, and the readers of the earlier sets settled them.
- **The smallest run inside a substitution.** Where a note gives the old words and the new, the words that stand in both keep the source they had, at the ends of the new words and in the middle of them. The marks are the runs the Act supplied: one substitution can leave several marks, or none. Where "State Council on Developmental Disabilities" replaced "State Planning Council", the mark is "on Developmental Disabilities". Where "protection" replaced "Protection", the mark is "p".
- **Digits.** A number or a year takes the smallest run of digits that changed: "5" where "section 125" replaced "section 124".
- **A citation the editors rewrote** is one run that begins with its first word ("section 6921 of this title", "part A of subchapter IV"), and its `orig` begins with the same word.
- **A Code citation, or "chapter" or "subchapter", inside words an Act inserted or substituted** is the editors', with the Act's words as its `orig` when a note or the statute text shows them, although the note quotes the inserted words in the Code's form. It is the Act's amendment only where a note says the Act substituted one Code citation or Code word for another, and then only the part that changed is the Act's.
- **A designator an Act inserted or redesignated** is marked with its parentheses.
- **Words the editors left out.** Where the Code leaves out words of the Act and puts none in their place, nothing is marked, and the words on either side keep their source. "title 5" where the Act reads "title 5, United States Code" is the Act's: the editors dropped ", United States Code" and supplied no word. A citation that differs from the Act's by such words alone is not one the editors rewrote, and a mark that runs through it keeps its source.

**Headings.** A heading (an `H` segment) is the Act's when the Act's own text carries it word for word, allowing for capitals and for the dash that follows it. Otherwise it is the editors'. A heading that leaves out, adds or changes a word of the Act's heading is the editors', and "the" is a word: "Director of Foundation" is the editors' where the Act prints "Director of the Foundation". A word more or a word fewer is not one of the differences of `ocr` text set aside under **OCR**. Give `H*` as a base to set every heading at once, and name a heading by its id where it differs. A heading takes `H*` when you give it; otherwise it takes its provision's base.

**Designators.** A designator such as "(a)" belongs with its provision. The section number is the Code's and is not in the text you are given.

**Noted errors.** Where a footnote or a note records an error in the statute ("So in original.", "probably should be"), add an entry to `errors` quoting the words the footnote or note is about, with the footnote or note paragraph in `ref`. This does not change the source of those words. A footnote that only points to another note ("See References in Text note below.") is not an error.

**OCR.** Never treat a difference between the Code and `ocr` statute text as a change. Spelling, punctuation, capitals and spacing in `ocr` text are unreliable. A difference from `ocr` text counts only when a note states the change or it is one of the editors' regular substitutions listed above.

**Differences from GPO text.** If the Code differs from `gpo` statute text and neither a note nor one of the editors' regular substitutions explains it, do not mark it. Report it in `differences`.

**Compiled text.** `compiled` statute text is in the Act's own words: "this Act" and "this title", the Act's own section numbers, and the Act's headings. Use it as you use `gpo` text to recognise the editors' changes, to give `orig` and to decide a heading. It is the Act as amended, so it does not show which words the Act had when it was enacted: the credit and the notes say which Act supplied a word, and a word or a provision that a note gives to a later Act is that later Act's. A difference from `compiled` text that neither a note nor one of the editors' regular substitutions explains is reported in `differences` and not marked.

# Basis

Every base and every mark states what it rests on.
- `credit`: the source credit alone (the enacting Act of the section).
- `note`: a note paragraph, named in `note` (for example `N2.3`).
- `footnote`: a footnote, named in `note` (for example `F1`).

The `note` field holds one id, such as `N2.3` or `F1`, or is empty. An explanation goes in `why`.
- `statute`: a comparison with the statute text you were given for that source.
- `form`: the form of the Code itself, such as a citation in square brackets.

# Quoting

`quote` is copied exactly from the segment and has to pick out one place in it. If the words occur more than once in the segment, also give `within`: a longer run copied from the same segment that contains `quote` once and itself occurs once. Leave `within` empty otherwise. Never quote across a `[^F1]` marker unless the mark covers the words on both sides of it.
