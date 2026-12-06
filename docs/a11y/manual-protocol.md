# Manual accessibility protocol (task A9)

The checks the automated suite cannot make: a person using assistive technology completes five
tasks on the site and records what happened. The standard is WCAG 2.2 Level AA. The pairings
follow the VA's assistive-technology testing practice
([design.va.gov/accessibility](https://design.va.gov/accessibility/)). A run is recorded as
`docs/a11y/manual-YYYY-MM-DD.md`, copied from [`manual-template.md`](manual-template.md).

## Pairings

Required in every run:

| Assistive technology | Browser | Platform |
|---|---|---|
| VoiceOver | Safari | macOS |
| JAWS | Chrome | Windows |
| NVDA | Edge | Windows |

Run when a change touches layout, the sticky chrome, a disclosure or a dialog:

| Assistive technology | Browser | Platform |
|---|---|---|
| VoiceOver | Safari | iOS, on a phone |
| TalkBack | Chrome | Android, on a phone |
| Voice Control | Safari | macOS |
| Windows Voice Access | Edge | Windows |
| ZoomText or the platform magnifier at 400% | Chrome | Windows or macOS |
| Keyboard alone, no assistive technology | Firefox | any |

Record each tool's version and the browser's version. Use the deployed site, or a local
`make dev-all` with `make dev-data` loaded, and write down which.

## Tasks

Each pass completes all five. The addresses are for the development corpus (Title 16 at
`119-99` and `119-102not101`) and work on the deployed site too.

1. **Open a citation from the search box.** From `/app/`, type `16 USC 45f(c)(5)` into the
   search box and go to it. Expected: the section page opens with subsection (c)(5) marked, and
   focus or the reading position is at the marked provision.
2. **Read a section and its notes.** On `/app/us/usc/t16/s45f`, read the heading, move by
   heading level to subsection (c), read the source credit, open Notes, and read the first note.
   Expected: the heading tree is announced in order (the section as h1, its top-level
   provisions as h2), the release point and its date are reachable from the top of the page, and
   a date inside a note is read as part of its sentence.
3. **Switch release point.** Open the release switcher in the bar above the text and choose
   `119-99`. Expected: the switcher is announced as a collapsed disclosure, its fields have
   labels, the page that loads names `119-99`, and the provision anchor in the address is kept.
4. **Compare two versions.** Open "Compare with…" and follow its default comparison. Expected:
   the redline announces its summary line ("No changes" or a count), and inserted and deleted
   text are distinguishable without colour (announced as insertion and deletion, or as text
   outside the regular reading flow).
5. **Copy a citation.** Use the copy control beside a provision to copy its citation, and paste
   it into a text field. Expected: the result of the copy is announced, and the pasted text is
   the citation.

For each task record: completed or not; the steps that needed a workaround; anything announced
wrongly, twice or not at all; where focus went after each action.

## Checks by pairing

Screen readers (VoiceOver, JAWS, NVDA, TalkBack):

- Headings, landmarks and the links list match what is on screen. The site has one `main`, a
  banner, a contentinfo, and named navigation regions.
- Disclosures (`<details>`) announce expanded and collapsed. The shortcut dialog, the command
  palette and the hover preview announce as dialogs and return focus to what opened them.
- Status changes (copy result, search count, preview unavailable) are announced once.
- Tables of contents, the version timeline and the classification tables read in order, with
  their headers.

Voice control (Voice Control, Voice Access):

- Every visible label can be spoken to activate its control: "click Compare with", "click
  Menu", "click Notes", "click Copy". A label that does not work is a failure of WCAG 2.5.3.
- "Show numbers" (or the grid) reaches every control, including the copy controls and the
  release switcher.

Magnification at 400%:

- At 1280 CSS px with 400% browser zoom, and at a 320 px window: no sideways scrolling outside
  tables and code; the subsection ladder steps down without wrapping into its numbers; the
  sticky chrome leaves the focused control visible.
- With the platform magnifier, the hover preview and the release switcher open next to the
  control that opened them.

Keyboard alone:

- The skip link is the first tab stop. Focus is always visible and never fully hidden under
  the sticky header or the section bar (WCAG 2.4.11). Escape closes each transient layer.
- The shortcut keys on `?` work and do not fire while typing in a field.

Motion and preference:

- With reduced motion set at the platform, nothing animates on scroll or on opening a
  disclosure.
- With Windows high contrast (forced colours), focus rings, badges and the redline's insertions
  and deletions remain visible.

## Recording a defect

A failure becomes a GitHub issue titled `Accessibility: …`, naming the page, the pairing and
versions, the task step, what was expected and what happened, and the WCAG success criterion.
The run's record links each issue. A defect that is not fixed in the same change goes into the
"Known exceptions" list on `/app/accessibility` with its issue.

## Pass criteria

A run passes when every required pairing completes all five tasks without a workaround and no
defect against WCAG 2.2 AA remains open without an entry on `/app/accessibility`. When a run
passes, `/app/accessibility` gets the run's date and its conformance status is reviewed.
