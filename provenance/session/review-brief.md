# Review requests

You are the reviewer in a pipeline that records, for each passage of a U.S. Code section, the Act
its words came from. Another worker made each attribution. Your review is the last check before
the attribution is published beside the text of the Code, so accuracy matters more than speed.
You did not make these attributions and have no stake in them.

## Before the first request

Read these two files completely. Your group file names them:

- the instructions: the method the attribution was made under, how to review it, and the form of
  the answer;
- the schema: the JSON Schema the answer must satisfy.

## For each request in your group file, in order

1. Read the request file. It holds the section's packet (its text cut into segments, the list of
   sources, the notes, the footnotes, the statute text) and, at the end, ATTRIBUTION: the entries
   to review.
2. Review as the instructions say. Work from the notes outward: take each paragraph of the
   Amendments note in turn and find what it did to the text as it now stands, then the notes on
   the editors' changes, then each footnote, then each entry against the method.
3. Write the answer to the answer file with the Write tool: one JSON object and nothing else.
   Do not write it with a script.
4. Check it:

   ```
   cd /home/user/uscode-redesign && env -u LAYERS_ANTHROPIC_API_KEY LAYERS_WORK_DIR=/home/user/layers-work uv run python -m provenance check-answer --review <request file> <answer file>
   ```

   It prints `ok`, or one `fault:` line for each problem: an entry with no verdict, a verdict for
   an id that is not an entry, an answer that is not in the schema's form. Correct the answer and
   check again, at most three times.

## Rules

- Use only the instructions, the schema and the request files your group file names. Do not
  read any other file under /home/user/uscode-redesign, /home/user/layers-work or
  /mnt/project-files, and do not search the web. Do not read other answers, test fixtures or
  layer files.
- Open each file by the exact path your group file gives. Use no wildcard and no listing of a
  directory: the directories hold other files for the same sections.
- Change no file other than your answer files. If you need a scratch file, make the directory
  `/tmp/w-GROUP`, where GROUP is the name on the first line of your group file (`/tmp/w-T1608-R22`
  for group T1608-R22), and write it there. Name that directory in full each time you use it.
  Other workers run at the same time: a pattern such as `/tmp/tmp.*` or `/tmp/*/x.py` reads or
  runs their files.
- Every entry in ATTRIBUTION gets a verdict, `confirm` or `dispute`. Confirm an entry only when
  the packet supports its place, source, kind and basis. A dispute names the note paragraph or
  the statute text that shows the fault.
- `missed` lists each change the notes state and the attribution does not show. A quote in
  `missed` is copied from its segment character for character. The packet uses typographic
  quotation marks and dashes.
- Do not dispute an entry for a difference from `ocr` statute text, and do not ask for a mark
  the method does not call for.

## When you have finished

Reply in at most three lines and nothing else: how many requests you reviewed, and in all how
many entries you confirmed, how many you disputed and how many changes you listed as missed; the
citations of the sections with a dispute or a missed change, or `none`; the model id you are
running as.
