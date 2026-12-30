### What is attributed

The text attributed is the text of a section in force at the newest release point: its number,
its heading and its provisions, without the source credit and the notes. The text is divided into
passages, and every character of it is in one passage. A passage has one source:

- the Act that enacted the section;
- an Act that amended it;
- the Code's editors;
- none, where the Code's notes do not settle one.

A section that is repealed, omitted or transferred is not attributed.

### What is read for a section

- The section's text, source credit and notes, from the files of the Office of the Law Revision
  Counsel.
- The text of each provision of an Act that the source credit or a note cites, from the
  [Statutes at Large site](https://statutes.linkedlegislation.org).

The sources a section can have are the Acts in its source credit, the Acts named in its notes,
and the editors. The Revised Statutes, and a joint resolution the credit cites by its number, are
sources where the credit cites them.

### Steps

1. **Collect.** A program gathers what is read for one section and lists the sources the section
   can have.
2. **Attribute.** A language model reads that material and answers in a fixed form: the Act each
   provision comes from, and each run of words inside a provision that comes from another source.
   For each run it quotes the words and names the source, the kind of change and the paragraph of
   the notes the attribution rests on.
3. **Check.** A program that uses no model checks the answer. Every source is on the section's
   list. Every provision, note paragraph and footnote the answer names exists. Every quotation
   picks out one place in the text. No two runs overlap. The program then lays the answer over
   the text and writes the passages, which joined in order are the text.
4. **Review.** A second request gives the model the same material with the checked attribution
   and asks for a verdict on each entry, and for any change the notes state that the attribution
   leaves out. The section passes when every entry is confirmed and nothing is left out.
5. **Return.** A section that fails the check or the review is attributed once more, with what
   was found. A section that fails again is held, and has no sources.
6. **Findings.** The model of the session that runs the build reads the disputed points of a held
   section against the credit, the notes and the Act's text, and writes findings. The section is
   attributed and reviewed again with the findings in both requests, and passes or stays held.

A section whose text is over 12,000 words is read in parts of at most 6,000 words, cut between
its provisions. Each part is read with the paragraphs of the notes that bear on its provisions
and the Act texts those paragraphs cite, and the parts' attributions are joined into the
section's one file. [42 U.S.C. 1395ww](/app/us/usc/t42/s1395ww?view=sources) was read in 12 parts.

Each file names the model and the instructions it was built with. The model is `claude-opus-5-6`
for the sets built from December 23, 2026, and `claude-opus-5-5` for the sets built before.

### Rules of attribution

1. A passage goes to the Act whose words it now is. A provision that a later Act restated in full
   goes to the restating Act for all of its words, including words the earlier text also had: one
   the Code's note says the Act amended "generally", or one the Act reprinted "to read as follows"
   with no note on what it changed.
2. Where the Code's note lists the separate changes an Act made to a provision, each passage keeps
   its own source, also where the Act reprinted the whole provision "to read as follows". In
   [52 U.S.C. 10301](/app/us/usc/t52/s10301?view=sources) the words of 1965 are marked as the
   1965 Act’s, and the words the 1975 and 1982 Acts put in are marked as theirs.
3. The section's source credit and the Code's notes decide each attribution. The text of an Act is
   used to find a passage and to recognise the editors' words. Where a note and the text of an Act
   disagree about what the Act did, the note is followed.
4. The Act's text is treated as authoritative when it comes from GPO's public law files, which
   begin with the 113th Congress, or from volume 117 of the Statutes at Large or later. Earlier
   text on the Statutes at Large site is read from page images, and a difference between it and
   the Code is not recorded as a change.
5. A heading is the Act's where the Act's text carries it word for word and the editors'
   otherwise: a heading that leaves out "the" of the Act's heading is the editors'. The section
   number is the editors'.
6. Words the editors put in place of the Act's are the editors': "this chapter" where the Act
   says "this Act", a date where the Act says "the date of enactment of this Act", a Code section
   where the Act cites its own section. The smallest run that changed is marked: "chapter" in
   "this chapter".
7. A change the editors made to carry out a law that did not amend the text, such as a transfer of
   functions, is marked as the editors' under that law.
8. Where the Code notes an error in the statute, the words keep their source and carry the
   error mark.
9. Words whose source the notes do not settle are marked as not determined.
10. The Revised Statutes are the source of a section's words where the source credit cites them
    first and no later Act in the credit restated the section.
11. An Act's section is read in the division of the Act that the Code cites. Where the Statutes at
    Large site does not show which of several sections of that number is the one cited, no text of
    the Act is used for it.
12. The Act text read for a section is the section as the Act enacted or added it. Where one
    provision of an Act sets out several sections in quoted text, the text is the one section the
    Code section is, with the heading the Act prints above its number. Where the source credit
    gives the number a section had when it was enacted (`§ 413, formerly § 412`), the text is the
    section of that number. A section the source credit names in a list
    (`§§ 308(g)(8)(D), 384`) is read like the first. In a title enacted as positive law the
    section is read under its number in the Code, also where the Act sets the title out without
    quotation marks, and where the source credit cites the Act by a page or by the provision that
    enacts the title.
13. Where the Statutes at Large site holds no text of a public law and holds its Statute
    Compilation, the Act's words are read from the compilation, which prints the Act with its
    later amendments carried out. The source credit and the notes decide which Act supplied each
    word. The sections of Title 42, chapter 116, are read that way: in
    [42 U.S.C. 11001](/app/us/usc/t42/s11001?view=sources) "October 17, 1986" is the editors' for
    the Act's "the date of the enactment of this title".
14. Where the Code leaves out words of an Act and puts none in their place, the words on either
    side keep their source: "title 5" where the Act reads "title 5, United States Code" is the
    Act's.
15. Where the Code cites a provision of an Act that a law enacts by reference or sets out
    (`Pub. L. 106–398, § 1 [div. C, title XXXVI, § 3602]`), the provision is read from the page
    of the Statutes at Large that the source credit cites for it (`114 Stat. 1654A–495`).

### The file and the check on the page

A section's sources are one file, a layer over one version of the section: the passages in order,
each with its source, the note paragraphs they point to, and the length and SHA-256 of the text
they were made for.

A section page fetches the file when the **Sources** control or the list of sources is first
opened. The view compares the text on the page with the file: its length, its SHA-256 and the
passages joined in order. When they agree it marks the passages. When they differ it marks
nothing and says _Sources are not available for this version of the text._ Closing the view puts
the page's own text back.

A file is made for one version of a section as the Code publishes it: its text, source credit and
notes. When a release point changes any of them, the file no longer applies, and the section has
no sources until they are prepared again.

### Limitations

- An attribution is a language model's reading of the source credit and the notes. A program
  checks its form and a second request reviews its substance. A person has not read each section,
  and the Office of the Law Revision Counsel has not reviewed the attributions.
- The view does not test the Code's editorial decisions.
- A provision that a later Act restated in full goes to the restating Act. The earlier origin of
  its words is not recorded.
- The text of an Act before volume 117 of the Statutes at Large is read from page images. An
  attribution to such an Act rests on the notes.
- The Statutes at Large site holds no text of the Act of Aug. 16, 1954, ch. 736 (68A Stat.), which
  enacted the Internal Revenue Code. The sections of Title 26 were attributed without it.
- A section in force with no source credit has no sources (19 U.S.C. 1202, 25 U.S.C. 5807). A
  section whose credit cites its Act by a date and a chapter alone has none either
  (16 U.S.C. 616).
- Sources are prepared for the newest release point. A page that shows an earlier release point
  has no **Sources** control.
