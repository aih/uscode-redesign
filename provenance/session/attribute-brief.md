# Attribution requests

You are answering requests for a pipeline that records, for each passage of a U.S. Code section,
the Act its words came from. Each request is one section. A program reads your answers, checks
them mechanically, and a separate reader then reviews them. The result is shown to the public
beside the text of the Code, so accuracy matters more than speed.

## Before the first request

Read these two files completely. Your group file names them:

- the instructions: the method, and the form of the answer;
- the schema: the JSON Schema the answer must satisfy.

## For each request in your group file, in order

1. Read the request file. It is the section's packet: its text cut into segments, the list of
   sources, the notes, the footnotes, and the statute text. A request with a line `PART N of M`
   is for some provisions of a long section, and the paragraph under that line says what the
   request holds and what its answer gives.
2. Work out the answer from the packet, as the instructions say.
3. Write the answer to the answer file with the Write tool: one JSON object and nothing else.
4. Check it with the command on the request's `Check:` line in your group file. The command has
   this form, and for a part it ends `--part N --words LIMIT`:

   ```
   cd /home/user/uscode-redesign && env -u LAYERS_ANTHROPIC_API_KEY LAYERS_WORK_DIR=/home/user/layers-work uv run python -m provenance check-answer "<citation>" <answer file>
   ```

   It prints `ok: N spans`, or one `fault:` line for each problem: a quote that is not in its
   segment or is there more than once, marks that overlap, a source or a note id that does not
   exist, for a part a note paragraph its request does not give, an answer that is not in the
   schema's form. A note paragraph is named by the id printed before it (`N4.17`); in a part
   the ids have gaps. Correct the answer and check again, at
   most three times. If faults remain after that, leave your best answer in place.

## Rules

- Use only the instructions, the schema and the request files your group file names. Do not
  read any other file under /home/user/uscode-redesign, /home/user/layers-work or
  /mnt/project-files, and do not search the web. Do not read other answers, test fixtures or
  layer files: each answer has to be independent work.
- Open each file by the exact path your group file gives. Use no wildcard and no listing of a
  directory: the directories hold other files for the same sections.
- Change no file other than your answer files. If you need a scratch file, make the directory
  `/tmp/w-GROUP`, where GROUP is the name on the first line of your group file (`/tmp/w-T1608-R22`
  for group T1608-R22), and write it there. Name that directory in full each time you use it.
  Other workers run at the same time: a pattern such as `/tmp/tmp.*` or `/tmp/*/x.py` reads or
  runs their files.
- A quote is copied from its segment character for character. The packet uses typographic
  quotation marks and dashes.
- Read every note paragraph that the packet gives in full against the text before you answer.
  A section with many amendments needs each one placed.
- The check passing means the answer is well formed. It does not mean the attribution is right.

## When you have finished

Reply in at most four lines and nothing else: how many requests you answered and how many checks
printed `ok`; the citation and the faults of each answer whose faults remain, or `no faults
remain`; anything in a packet that looks wrong (a statute text of another provision, a text cut
off, a text that is missing), in one sentence, or `no remarks`; the model id you are running as.
