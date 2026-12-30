# Sets

A set is a list of sections built and published together. Its descriptor is a
JSON file here: `id`, `title`, and `sections`, each a citation the site's
`/api/v1/citation` resolves or an identifier that begins `/us/usc/`. A section
of an appendix title is listed by its identifier (ADR-0110).

`pilot.json` is the thirty demonstration sections the token and cost
measurement runs over.

`demo-hand.json` is the two sections attributed by hand, 16 U.S.C. 1241 and
20 U.S.C. 1681. Its `published` member names the manifest under
`provenance/store/`, which holds that set's files in the published layout
(ADR-0102, ADR-0103). `scripts/layer_fixture.py` writes the descriptor and the
store from the hand answers under `tests/fixtures/layers/`.

`t20-ch38.json` is 20 U.S.C. chapter 38, sections 1681 to 1689.
`demo-sections.json` is the other demonstration sections: 42 U.S.C. 2000d to
2000d–7 and 2000e–2, 15 U.S.C. 1 to 7, 47 U.S.C. 230, 52 U.S.C. 10301 and
29 U.S.C. 206. `t27.json` is Title 27, the 22 sections in force, of which 20
passed. The three were built in a session with `python -m provenance run
--set ID --session` (ADR-0106), and their files are under `provenance/store/`
too. `t27-s203-s207.json` is the two sections `t27` held, built the same way
under the third prompts (ADR-0108).

`t18a.json` is Title 18 Appendix, 26 sections: the Interstate Agreement on
Detainers Act (Pub. L. 91–538, sections 1 to 9) and the Classified Information
Procedures Act (Pub. L. 96–456, sections 1 to 16 and 9A). `t24.json` is
Title 24, the 59 sections in force. Both were built in a session under the
third prompts on 2026-12-06 (ADR-0110), and every section of both passed.

`t52.json` is Title 52, the 170 sections in force other than 10301, which
`demo-sections` holds. It was built the same way on 2026-12-06, and 168
passed. Its `findings` are for 52 U.S.C. 20301, 30111 and 30113, which went
back a second time: 30113 passed, and 20301 and 30111 are held.

`t45.json` is Title 45, the 213 sections in force. It was built the same way
on 2026-12-06, and 210 passed. Its `findings` are for 45 U.S.C. 231a, 231f,
362, 743 and 744, which went back a second time: 231f and 743 passed, and
231a, 362 and 744 are held.

`t8.json` is Title 8, 269 of the 286 sections in force. 8 U.S.C. 1101, 1153,
1182 and 1184 are in no set, and 1103, 1186b, 1187, 1201, 1222, 1231, 1255,
1324, 1324b, 1356, 1380, 1381 and 1612 are not in this one. It was built the
same way on 2026-12-06, and all 269 passed. Its `findings` are for 8 U.S.C.
1284, 1306, 1451 and 1455, which went back a second time and passed.

`t8-2.json` is those thirteen sections, built on 2026-12-06 with the collector
of ADR-0114. Ten passed. Its `findings` are for 8 U.S.C. 1201, 1255 and 1356,
which went back a second time, and all three are held.

`t47.json` is Title 47, the 403 sections in force at 119-136. It was built the
same way on 2026-12-07, and 402 passed. Its `findings` are for 47 U.S.C. 152,
312, 319, 504, 556 and 923, which went back a second time: five passed, and
504 is held.

`t30.json` is Title 30, the 580 sections in force at 119-134. It was built the
same way on 2026-12-07, and 579 passed. Its `findings` are for 30 U.S.C. 3, 5,
6, 7, 39, 201, 541, 802, 814, 816, 902, 924, 1001, 1002 and 1005, which went
back a second time: fourteen passed, and 39 is held.

`t8-3.json`, `t47-2.json` and `t30-2.json` are the sections of Titles 8, 47 and
30 built again with the Act text of ADR-0116: 91, 91 and 26 sections, listed
by identifier, built in a session on 2026-12-07. A set that sorts after
another supplies a section both hold, so each replaces the layers of `t8` and
`t8-2`, `t47` and `t30` for the sections it passes. A section one of them
holds back keeps the layer the earlier set published.

In `t8-3`, 90 passed. Its `findings` are for 8 U.S.C. 1154, 1158, 1228, 1321,
1324b, 1356, 1361 and 1534, which went back a second time: seven passed, and
1356 is held, as it is in `t8-2`. In `t47-2`, all 91 passed. Its `findings`
are for 47 U.S.C. 396 and 646, which went back a second time and passed. In
`t30-2`, 23 passed. Its `findings` are for 30 U.S.C. 226 and 1232, which went
back a second time and are held, and 613 is held after the review's own
return; the three keep their layers of `t30`.

`t29.json` is Title 29, the 715 sections in force at 119-134, built in a
session on 2026-12-07 with the collector of ADR-0116. 708 passed. Its
`findings` are for 29 U.S.C. 49f, 49l–2, 213, 504, 705, 721, 764, 773, 791,
792, 796c, 1022, 1053, 1055, 1853, 2611 and 2618, which went back a second
time: thirteen passed, and 213, 705, 721 and 1055 are held. 713, 714 and 715
are held after the review's own return: the review gives each heading to the
editors, and Pub. L. 105–220 prints the heading on the line above “Sec. 14.”,
“Sec. 15.” and “Sec. 16.”, outside the quoted section the collector read.
The set holds 29 U.S.C. 206 and supplies it in place of `demo-sections`.

`t29-2.json` is the 34 sections of Title 29 whose requests changed when the
collector began to read the heading an Act prints above a quoted section's
number (ADR-0116's addendum): 29 U.S.C. 701 to 716, 718, 760 to 765, 780 to
785, 795g, 795h, 795j, 795k and 795m. Built in a session on 2026-12-07; all
34 passed, 705, 713, 714 and 715 among them. Its `findings` are for 29 U.S.C.
716, which went back a second time and passed. It supplies the 34 in place
of `t29`.

`t34.json` is Title 34, the 786 sections in force at 119-121, built the same
way on 2026-12-07. 785 passed. Its `findings` are for 34 U.S.C. 10352, 11202,
12402 and 20101, which went back a second time: three passed, and 20101 is
held.

`t34-2.json` is 134 sections of `t34` that have a newer version at release
point 119-154 and whose requests are those of 119-121 but for the line that
names the release point. It was built on 2026-12-09 with `run --set t34-2
--session --offline --carry-from 119-121` (ADR-0122): 134 attributions, 13
returns and 147 reviews read from the store, nothing sent, 134 passed. Seven
members of `t34` with a newer version are not in it: 34 U.S.C. 10152 and
10281, whose text changed, and 10251, 10381, 21112, 21116 and 30109, whose
notes changed. They are in `t34-3`.

`t34-3.json` is those seven sections and 34 U.S.C. 21132, which is new at
119-154. It was built on 2026-12-09 through Message Batches with `run --set
t34-3 --offline --count-stored --wait N`: 23 requests in five batches, billed
$2.13; its report counts 8 attributions ($0.71), 4 returns ($0.39) and 11
reviews ($1.02). All 8 passed, 3 of them after the review's own return. It has
no `findings`.

`t19.json` is Title 19, 873 of the 874 sections in force at 119-149, listed
by identifier and built the same way from 2026-12-07 to 2026-12-09. 19 U.S.C.
1202, the Harmonized Tariff Schedule, is left out: the Code prints a heading
there with no source credit. 871 passed. Its `findings` are for 19 sections
that went back a second time: 58c, 68, 1313, 1321, 1333, 1351, 1441, 1451,
1505, 1514, 1516a, 1592, 1671d, 1673c, 1677i, 2241, 2253, 2291 and 2703a.
17 passed, and 1451 and 2703a are held.

`t50.json` is Title 50, 938 of the 939 sections in force at 119-121, listed
by identifier in the order of the site's table of contents on 2026-12-09. 50
U.S.C. 4565 is left out: its text is 12,796 words, over 12,000. It was built
on 2026-12-09 through Message Batches from a Claude Code session with
`python -m provenance run --set t50 --offline --count-stored --wait N`, the
command run again after each exit 75, and published with `python -m provenance
publish --set t50 --to provenance/store --write`. 931 passed. The build was
2,061 requests in seven batches, billed $47.92. Its report counts 2,065
answers and $48.05, since four reviews were read from the store a second
time: 938 attributions ($19.95), 106 returns ($4.92) and 1,021 reviews
($23.17). Its `findings` are for 18 of the 19 sections held
after the review's own return: 98e, 1842, 1862, 1871, 1903, 3024, 3079, 3099,
3104, 3517, 3520, 3806, 3809, 3812, 4025, 4235, 4309 and 4331. 12 of the 18
passed. 1871, 3079, 3520, 3806, 3809 and 4025 are held on a review's dispute
after the return on findings. 3803 has no finding and is held: its text has
words the 1948 Act's ocr text lacks, no note names the Act that added them,
and the text read for the Act of June 19, 1951, is the page its credit cites
(65 Stat. 76), which does not hold them.

`t2.json` is Title 2, the 1,028 sections in force at 119-121, listed the same
way and built the same way on 2026-12-09. 1,017 passed. The build was 2,202
requests in seven batches, billed $37.94; its report counts 2,203 answers and
$37.95: 1,028 attributions ($16.66), 91 returns ($3.24) and 1,084 reviews
($18.05). Its `findings` are for 1927, 4301, 4573, 6112, 6117, 6314
and 6631; 5 of the 7 passed, and 6112 and 6117 are held. Nine sections are
held with no finding: 137c, 2004, 2005, 2006, 2007, 2008, 2009, 2182 and
5308. The source credit of each begins with a joint resolution cited by
number (`May 28, 1908, No. 30, 35 Stat. 578`, `Joint Res. No. 9, Jan. 27,
1894`, `P. Res. No. 1`), which the collector did not list among a section's
sources when the set was built, so the section had no base to name.

`t2-2.json` is the 13 sections of Title 2 whose source credit cites a joint
resolution by its number: those nine and 2 U.S.C. 132a, 2001, 2010 and 2011,
which passed in `t2`. The collector lists the resolution as a source
(ADR-0119). It was built the same way on 2026-12-09: 32 requests in six
batches, billed $0.53. 12 passed. 2 U.S.C. 137c has a finding and is held:
the second review listed “of Columbia”, in the name of the district court, as
a passage no note places, and the third review disputed the mark that says
so.

`t48.json` is Title 48, the 383 sections in force at 119-121, listed the same
way and built the same way on 2026-12-09. 382 passed. The build was 826
requests in eight batches, billed $12.09; its report counts 827 answers and
$12.09: 383 attributions ($5.26), 33 returns ($1.01) and 411 reviews ($5.82).
Its `findings` are for the five sections held after the review's own return:
746, 1614, 1806, 1921d and 1986. Four passed. 1986 is held: the review's
verdict on the base of its headings is a dispute, the reason it gives ends by
saying the entry is right, and each return on a finding gave the same answer.

`t15-sb.json` is Title 15, chapters 14A, 14B, 95 and 97: 174 of the 177
sections in force at 119-134, listed the same way and built the same way on
2026-12-09. 15 U.S.C. 636, 637 and 638 are left out: the text of each is over
12,000 words. 171 passed. The build was 407 requests in nine batches, billed
$19.89. Its report counts 398 answers and $18.12, since a return on a
finding that a later finding replaced is in the bill and not in the report:
174 attributions ($6.57), 30 returns ($3.25) and 194 reviews ($8.30). Its
`findings` are for 634, 648, 657a, 657r, 662 and 683, which were held after
the review's own return; 648, 657a, 657r, 662 and 683 went back a second time
with a fuller finding. 634, 657a, 657r and 683 passed. 648 and 662 are held
on a review's dispute after the return on findings, each review naming a
passage the one before did not. 644 is held with no finding: its text is
11,694 words and the attribution stopped at the limit of its answer.

`held-1.json` is 33 sections that passed in no set on 2026-12-09: the 34
sections held in the sets of Titles 2, 8, 15, 19, 29, 30, 34, 42, 45, 47, 48,
50 and 52, less 15 U.S.C. 644. It is listed by identifier and has `"review":
"informed"`: the review that follows a return on `findings` holds the findings
(ADR-0121). It was built on 2026-12-09 through Message Batches with `run --set
held-1 --offline --count-stored --wait N`, in four runs with four lists of
findings: 110 requests in 13 batches, billed $17.33. Its report counts 132
answers and $16.69, the answers of the last run with those it read from the
store. 21 sections began at the return on findings, since their earlier
answers are in the store: 2 U.S.C. 137c, 6112 and 6117, 8 U.S.C. 1356, 15
U.S.C. 648 and 662, 19 U.S.C. 1451 and 2703a, 29 U.S.C. 213, 721 and 1055, 30
U.S.C. 39, 34 U.S.C. 20101, 48 U.S.C. 1986 and 50 U.S.C. 1871, 3079, 3520,
3803, 3806, 3809 and 4025. The other 12 began at the attribution: 8 U.S.C.
1201 and 1255, 42 U.S.C. 98, 201, 203 and 233, 45 U.S.C. 231a, 362 and 744, 47
U.S.C. 504 and 52 U.S.C. 20301 and 30111. 20 sections passed after the first
list (45 findings for 21 sections), 28 after the second (56 for 25), 30 after
the third (63 for 24) and 31 after the fourth (64 for 24). 42 U.S.C. 203 is
held on a fault of the check and has no finding: its third mark is the letter
“s” of “Institutes” in “The National Institutes of Health shall be
administered”, and every `within` that occurs once in the segment holds that
letter twice. 50 U.S.C. 3806 is held on seven disputes of the review after the
third list, each of a citation or a phrase marked whole where its note gives
some of the same words on both sides. The set was published a second time
with the layer of 34 U.S.C. 20101 on the section's version of 119-154, from a
run with `--carry-from 119-121` (ADR-0122).

`t6.json` is Title 6, the 552 sections in force at 119-121, listed by
identifier and built the same way on 2026-12-09. 11 sections with no status
are left out: 6 U.S.C. 621 to 629, 1402 and 1403 are not in the Code at
119-121, and the site serves their last text. 549 passed. The build was 1,163
requests in seven batches, billed $19.87; its report counts 1,160 answers and
$19.65: 552 attributions ($9.39), 32 returns ($0.81) and 576 reviews ($9.45).
Its `findings` are for 6 U.S.C. 601, which passed. A finding each for 563 and
571, written from the second review, was sent and taken out: the third review
disputed what the second had asked for. 464c, 563 and 571 are held in this
set and pass in `held-2`.

`held-2.json` is 6 U.S.C. 464c, 563 and 571, with `"review": "informed"`
(ADR-0121). It was built on 2026-12-09 through Message Batches: 10 requests
in six batches, billed $0.58, the earlier answers read from the store. All 3
passed. Each finding keeps the attribution as it was before a review's
dispute: a capital letter that differs from GPO's text stays in
`differences` (464c), the semicolon that an Act struck with “; and” and
inserted again takes no mark (563), and a word that stood before and after a
substitution is not the substituting Act's (571). 571 took three lists: the
return's request holds the last review's findings with the reader's, and the
first two returns followed the review. The third list says the review's
findings are set aside and gives the method's rule.

`t1.json`, `t9.json` and `t4.json` are Titles 1, 9 and 4, each enacted as
positive law by an Act of July 30, 1947 (ch. 388, ch. 392 and ch. 389): the
39, 33 and 47 sections in force at 119-121, listed by identifier in the order
of the site's search (`q=title:1&sort=citation`). They were built in a session
on 2026-12-12 with `python -m provenance run --set ID --session` (ADR-0106)
under the third prompts: 119 attributions and 119 reviews, answered by 27
`claude-opus-5-5` workers of a Claude Code session on the briefs of
`provenance/session/`, an attribution and its review by different workers.
All 119 sections passed their first review, so no section was returned, and
the three have no `findings`. The text read for each 1947 Act is the page the
credit cites, since the credit names no section of the Act. The packet of
1 U.S.C. 1 gives, as section 6 of the Act of June 25, 1948, ch. 645, the
section 6 of Title 18 that the Act enacts: the Statutes at Large site serves
the first section of that number in the law. The Act's own section 6, on 62
Stat. 859, restates 1 U.S.C. 1, and the layer has that Act as the section's
base on the Code's note.

`t3.json` is Title 3, enacted as positive law by the Act of June 25, 1948,
ch. 644: the 58 sections in force at 119-121, listed the same way. It was
built in a session on 2026-12-12 with the collector of ADR-0123: 58
attributions, 58 reviews, 2 returns and 2 second reviews, answered by 11
`claude-opus-5-5` workers. The first review confirmed every entry of 56
sections and returned 3 U.S.C. 103 and 104 with 3 disputes and 1 missed
change: in 103 a mark held digits the old and the new figure share, and in 104
the base of the section and of its heading is Pub. L. 91–67, which restated
it. Both passed their second review, and the set has no `findings`. The text
read for the 1948 Act is the page the credit cites. The packet of each of the
20 sections of chapter 5 holds its own section of Pub. L. 104–331, § 2(a),
which adds the chapter in quoted text (1,449 characters for 3 U.S.C. 401,
where the provision is 41,103), and the 58 requests are 69,168 words. The
packets of 3 U.S.C. 6 and 12 hold Pub. L. 98–497, § 107, up to the heading it
gives the section.

`t17.json` is Title 17, enacted as positive law by the Act of July 30, 1947,
ch. 391, and set out again in full by Pub. L. 94–553, title I, § 101: 149 of
the 150 sections in force at 119-121, listed the same way. 17 U.S.C. 115 is
left out: its text is 17,917 words and its request 37,006. The set was built
in a session on 2026-12-12 with the collector of ADR-0123: 149 attributions,
149 reviews, 10 returns and 10 second reviews, answered by 47
`claude-opus-5-5` workers. The first review confirmed every entry of 139
sections and returned 17 U.S.C. 101, 109, 111, 114, 119, 404, 507, 511, 512
and 701 with 12 disputes and 17 missed changes. Seven passed their second
review. 109, 119 and 701 are held, each disputed again: in 109 on the letter a
note says an Act added to "Copyright" and on which of two "copyright"s an Act
corrected, in 119 on two marks that hold a word the old and the new text
share, and in 701 on two such marks and three changes the review lists as
missed. The set has 146 layers and no `findings`. 139 of its packets hold the
section as an Act sets it out, 58 of them from Pub. L. 94–553, title I,
§ 101, whose XML holds the title's 73 sections without quotation. The
requests of 17 U.S.C. 111, 114 and 119 are 23,769, 32,733 and 37,406 words,
and each was answered and reviewed by a worker that had no other request.

`held-3.json` is 17 U.S.C. 109, 119 and 701, the sections `t17` held, with
`"review": "informed"` (ADR-0121) and a reader's findings for each. The
findings for 119 and 701 are the last review's: two marks of 119 leave out a
word the old and the new text share ("in", "to"), and the last sentence of
701(f) has three marks ("The rate of basic pay for e", "fixed in accordance
with" and "5376"). For 109, one finding keeps the mark on the "p" of the
first "copyright" in subsection (d), where 90 Stat. 2549 prints "coyright",
and one gives the letter "s" of "Copyrights" a `within` that ends with it
(ADR-0124). The run of 2026-12-12 read the answers `t17` stored, sent each
section back once with its findings, and reviewed the answers with the
findings: 3 returns and 3 reviews, answered by 4 `claude-opus-5-5` workers.
The review confirmed every entry of the three, and 3 passed.

`t17-s115.json` is 17 U.S.C. 115, which `t17` leaves out. It was built in the
same session: one attribution and one review, each by a worker that had no
other request (37,006 and 37,114 words). The review confirmed the 8 entries.
Pub. L. 115–264 is the base of subsections (a)(1), (b), (c), (d) and (e), and
the layer has 16 spans over 119,248 characters. The packet holds the first
12,000 characters of the Act's section 102(a)(3) and of its section
102(a)(4), which set out subsections (c) and (d), so 49% of the words the
layer gives the Act are in the Act's text as the packet has it.

`t5-01.json` to `t5-06.json` are Title 5, enacted as positive law by
Pub. L. 89–554: 1,126 of the 1,127 sections in force at 119-121, listed by
identifier in the order of the site's search (`q=title:5&sort=citation`).
5 U.S.C. 3108 is left out: its credit prints "Pub. L. 89– 554" as words with
no reference, and its packet lists no law.

| Set | Sections, first to last | Sections | Passed the first review | Returned | Passed the second review | Held |
|---|---|---|---|---|---|---|
| `t5-01` | 101 to 1508 | 181 | 170 | 11 | 8 | 552, 909, 1213 |
| `t5-02` | 2101 to 4802 | 218 | 210 | 8 | 7 | 3374 |
| `t5-03` | 5101 to 5949 | 230 | 212 | 18 | 11 | 5102, 5314, 5504, 5514, 5537, 5548, 5724b |
| `t5-04` | 6101 to 7906 | 153 | 145 | 8 | 5 | 6103, 7342, 7702 |
| `t5-05` | 8101 to 8992 | 253 | 228 | 25 | 16 | 8103, 8172, 8334, 8337, 8339, 8341, 8344, 8477, 8902 |
| `t5-06` | 9001 to 13146 | 91 | 91 | 0 | 0 | none |

The six were built in a session on 2026-12-12 and 2026-12-13 with the
collector of ADR-0123: 1,126 attributions, 1,126 reviews, 70 returns and 70
second reviews, answered by 224 `claude-opus-5-5` workers. The first review
confirmed every entry of 1,056 sections and returned 70 with 113 disputes and
120 missed changes. 47 passed their second review, the six sets have 1,103
layers and no `findings`, and 23 sections are held. The 1,126 attribution
requests are 2,293,376 words. Those of 5 U.S.C. 5315, 8339, 8334, 552, 8332,
5314 and 552a are 35,696, 30,645, 29,932, 27,853, 24,302, 22,970 and 20,717
words. A group of attribution requests or of returns held at most 30,300
words, and a group of reviews at most 25,200. The Statutes at Large site
answered 500 at every try for twelve addresses under `/us/pl/106/398`
(`/tVI/s661`, `/tX/s1076`, `/tX/s1087`, `/tX/s1087/f/4`, `/tXI/s1101`,
`/tXI/s1122`, `/tXI/s1122/a`, `/tXI/s1122/b`, `/tXI/s1134`, `/tXI/s1151`,
`/tXI/s1152` and `/tXI/s1153`), and a reference read that way has no statute
text (ADR-0105's addendum).

`held-4.json` is the 14 sections `t5-01` to `t5-04` held, with `"review":
"informed"` (ADR-0121) and a reader's findings for each. Every finding is the
last review's. In nine sections a mark leaves out letters, digits or words
the old and the new text share ("i" and "ii" in 552, "s 1343, 1344, and
1349(b)" in 3374, "7" in 5504 and 5514). In 5314, 5548, 6103, 7342 and 7702
marks are removed: the words were in the section as enacted, the Act struck
words and supplied none, or the note lists the Act's changes and does not
state the one marked. In 552, 909 and 5102 a
period or a semicolon an Act supplied is marked. The finding for 5314 quotes
the last item of the section as Pub. L. 89–554 enacted it, which the statute
text in the request does not reach. The run of 2026-12-13 read the answers
the four sets stored, sent each section back once with its findings, and
reviewed the answers with the findings: 14 returns and 14 reviews, answered
by 8 `claude-opus-5-5` workers. The review confirmed every entry, and 14
passed.

`held-5.json` is the 9 sections `t5-05` held, built the same way on
2026-12-13: 9 returns and 9 reviews, answered by 10 workers, and 9 passed.
Seven lists of findings are the last review's. In 8172, 8334 and 8344 a mark
leaves out what the old and the new words share ("902", "for the Armed
Forces", "n", "l", "Government Accountability"), and in 8337 an "or" that
stood before each change is not a mark. In 8477 the source of "1986" is
Pub. L. 100–238, the later of two Acts the notes record for the change. In
8341 one mark of Pub. L. 98–615 is seven: four of that Act and three of
Pub. L. 95–317, the last of them "of this title", which the review did not
list. The findings for 8339 quote subsections (d) and (e)(2) as Pub. L.
89–554 enacted them at 80 Stat. 575, read from the Statutes at Large site,
and add the semicolon of (f)(2)(A) to the four changes the review lists. Two
lists set the last review's findings aside. In 8103 the review lists two
changes that N4.1 does not state and that two `ocr` texts alone show. In 8902
the review joins two marks of Pub. L. 96–179 over words that stood before
the change.

`t35.json` is Title 35, enacted as positive law by the Act of July 19, 1952,
ch. 950: the 168 sections in force at 119-121, listed the same way. It was
built in a session on 2026-12-12 like `t1`, `t9` and `t4`: 168 attributions,
168 reviews, 13 returns and 13 second reviews, answered by 50
`claude-opus-5-5` workers. The first review confirmed every entry of 155
sections and returned 35 U.S.C. 1, 41, 102, 111, 145, 154, 156, 171, 202, 203,
291, 312 and 362 with 13 disputes and 8 missed changes. In seven the base of
the section or of a heading is another Act's on the Code's note, and in six a
mark held a word the old and the new text share. Each of the 13 passed its
second review, and the set has no `findings`. The text read for the 1952 Act is the page the credit
cites. The packets of 35 U.S.C. 41 and 311 to 318 hold the first part of
Pub. L. 112–29, § 11 or § 6(a), which is longer than the collector carries.

With the collector of ADR-0123, 50 of the 287 attribution requests of `t1`,
`t9`, `t4` and `t35` read differently: those of 1 U.S.C. 112b, of 4 U.S.C. 4
to 10 and 116 to 126, and of 35 U.S.C. 156, 200 to 211, 311 to 319 and 321 to
329, each of which now holds the section an Act sets out in quoted text. The
layers of the four sets are the ones built before that change.

`t42-01.json` to `t42-04.json`, `t42-ch6a-1.json` to `t42-ch6a-3.json`,
`t42-ch7-1.json` to `t42-ch7-3.json` and the 134 files named for one chapter,
`t42-ch8.json` to `t42-ch165.json`, are Title 42 in 144 parts: 6,638 of the
6,673 sections in force at 119-149, listed by identifier in the order of the
site's table of contents. A part ends at a chapter boundary, or at a
subchapter boundary in chapters 6A and 7, and has 1,000 sections or fewer.
`t42-05.json` to `t42-10.json` listed the chapters after chapter 7 that were
not built, and were removed on 2026-12-23, when each of those chapters became
a descriptor of its own. Each of the 134 has `published`. `t42-01` and
`t42-02` were built with
`deploy/layers-build.sh`. `t42-01` was built on the box through Message
Batches, and `python -m provenance record --set t42-01 --store
provenance/store --write` copied it into `provenance/store` and wrote its
`published` on 2026-12-09. 75 of its 79 sections passed: 42 U.S.C. 201 and 233 are
held on a review's dispute after one return, and 98 and 203 on a fault of the
check after one return. The build was 184 requests and $5.63.

`t42-02` was built on the box the same way and copied into the store with
`record` on 2026-12-16. 787 of its 813 sections passed and 26 are held. Its
report counts 1,808 requests and $62.06: 813 attributions, 105 returns and
890 reviews.

| Set | Sections | Chapters | Sections, first to last |
|---|---|---|---|
| `t42-01` | 79 | Chapter 1 to chapter 6A, subchapter I | 26 to 239l–3 |
| `t42-02` | 813 | Chapter 6A, subchapters II to IX | 241 to 300c–22 |
| `t42-ch6a-1` | 164 | Chapter 6A, subchapters X to XV | 300d to 300u–16 |
| `t42-ch6a-2` | 213 | Chapter 6A, subchapters XVII to XXIV | 300w to 300ff–140 |
| `t42-ch6a-3` | 136 | Chapter 6A, subchapters XXV to XXXI | 300gg to 300mm–64 |
| `t42-03` | 47 | Chapter 7, subchapters I to III | 301 to 506 |
| `t42-04` | 149 | Chapter 7, subchapters IV to X | 601 to 1206 |
| `t42-ch7-1` | 151 | Chapter 7, subchapters XI to XVII | 1301 to 1394 |
| `t42-ch7-2` | 124 | Chapter 7, subchapter XVIII | 1395 to 1395mmm |
| `t42-ch7-3` | 101 | Chapter 7, subchapters XIX to XXI | 1396 to 1397mm |
| `t42-ch8` | 65 | Chapter 8 | 1404a to 1440 |
| `t42-ch8a` | 49 | Chapter 8A | 1441 to 1490v |
| `t42-ch9` | 61 | Chapter 9 | 1501 to 1594f |
| `t42-ch11` | 5 | Chapter 11 | 1651 to 1655 |
| `t42-ch12` | 13 | Chapter 12 | 1701 to 1717 |
| `t42-ch13` | 32 | Chapter 13 | 1751 to 1769j |
| `t42-ch13a` | 21 | Chapter 13A | 1771 to 1793 |
| `t42-ch15a` | 11 | Chapter 15A | 1856 to 1856o |
| `t42-ch16` | 107 | Chapter 16 | 1861 to 1887 |
| `t42-ch16b` | 3 | Chapter 16B | 1900 to 1900b |
| `t42-ch18` | 5 | Chapter 18 | 1921 to 1926 |
| `t42-ch19b` | 54 | Chapter 19B | 1962 to 1962d–22 |
| `t42-ch20a` | 5 | Chapter 20A | 1975 to 1975d |
| `t42-ch21` | 81 | Chapter 21 | 1981 to 2000h–6 |
| `t42-ch21a` | 6 | Chapter 21A | 2000aa to 2000aa–12 |
| `t42-ch21b` | 5 | Chapter 21B | 2000bb to 2000bb–4 |
| `t42-ch21c` | 6 | Chapter 21C | 2000cc to 2000cc–5 |
| `t42-ch21d` | 4 | Chapter 21D | 2000dd to 2000dd–2 |
| `t42-ch21e` | 4 | Chapter 21E | 2000ee to 2000ee–3 |
| `t42-ch21f` | 12 | Chapter 21F | 2000ff to 2000ff–11 |
| `t42-ch21g` | 7 | Chapter 21G | 2000gg to 2000gg–6 |
| `t42-ch22` | 13 | Chapter 22 | 2001 to 2005f |
| `t42-ch23` | 236 | Chapter 23 | 2011 to 2297h–13 |
| `t42-ch24` | 52 | Chapter 24 | 2301 to 2394 |
| `t42-ch25` | 1 | Chapter 25 | 2414 to 2414 |
| `t42-ch27` | 1 | Chapter 27 | 2495 to 2495 |
| `t42-ch31` | 3 | Chapter 31 | 2641 to 2643 |
| `t42-ch32` | 3 | Chapter 32 | 2651 to 2653 |
| `t42-ch34` | 35 | Chapter 34 | 2704 to 2996l |
| `t42-ch35` | 117 | Chapter 35 | 3001 to 3058ff |
| `t42-ch37` | 6 | Chapter 37 | 3101 to 3108 |
| `t42-ch38` | 58 | Chapter 38 | 3121 to 3233 |
| `t42-ch40` | 4 | Chapter 40 | 3271 to 3274 |
| `t42-ch41` | 11 | Chapter 41 | 3331 to 3374 |
| `t42-ch42` | 2 | Chapter 42 | 3401 to 3402 |
| `t42-ch43` | 24 | Chapter 43 | 3501 to 3515e |
| `t42-ch44` | 26 | Chapter 44 | 3531 to 3550 |
| `t42-ch45` | 24 | Chapter 45 | 3601 to 3631 |
| `t42-ch49` | 11 | Chapter 49 | 3931 to 3941 |
| `t42-ch50` | 74 | Chapter 50 | 4001 to 4131 |
| `t42-ch51` | 7 | Chapter 51 | 4151 to 4156 |
| `t42-ch53` | 9 | Chapter 53 | 4271 to 4279 |
| `t42-ch55` | 59 | Chapter 55 | 4321 to 4370m–11 |
| `t42-ch56` | 5 | Chapter 56 | 4371 to 4375 |
| `t42-ch57` | 4 | Chapter 57 | 4391 to 4395 |
| `t42-ch59` | 6 | Chapter 59 | 4501 to 4527 |
| `t42-ch60` | 8 | Chapter 60 | 4541 to 4594 |
| `t42-ch61` | 27 | Chapter 61 | 4601 to 4655 |
| `t42-ch62` | 28 | Chapter 62 | 4701 to 4772 |
| `t42-ch63` | 7 | Chapter 63 | 4821 to 4846 |
| `t42-ch63a` | 15 | Chapter 63A | 4851 to 4856 |
| `t42-ch65` | 17 | Chapter 65 | 4901 to 4918 |
| `t42-ch66` | 51 | Chapter 66 | 4950 to 5085 |
| `t42-ch67` | 29 | Chapter 67 | 5101 to 5116i |
| `t42-ch68` | 106 | Chapter 68 | 5121 to 5207 |
| `t42-ch69` | 26 | Chapter 69 | 5301 to 5324 |
| `t42-ch70` | 25 | Chapter 70 | 5401 to 5426 |
| `t42-ch71` | 18 | Chapter 71 | 5501 to 5556a |
| `t42-ch73` | 37 | Chapter 73 | 5801 to 5891 |
| `t42-ch74` | 20 | Chapter 74 | 5901 to 5916 |
| `t42-ch76` | 8 | Chapter 76 | 6101 to 6107 |
| `t42-ch77` | 128 | Chapter 77 | 6201 to 6422 |
| `t42-ch78` | 8 | Chapter 78 | 6501 to 6507 |
| `t42-ch79` | 32 | Chapter 79 | 6601 to 6687 |
| `t42-ch80` | 24 | Chapter 80 | 6701 to 6736 |
| `t42-ch81` | 38 | Chapter 81 | 6801 to 6892 |
| `t42-ch82` | 115 | Chapter 82 | 6901 to 6992k |
| `t42-ch84` | 197 | Chapter 84 | 7101 to 7385s–16 |
| `t42-ch85` | 177 | Chapter 85 | 7401 to 7675 |
| `t42-ch86` | 12 | Chapter 86 | 7701 to 7709 |
| `t42-ch88` | 18 | Chapter 88 | 7901 to 7942 |
| `t42-ch89` | 13 | Chapter 89 | 8001 to 8013 |
| `t42-ch90` | 14 | Chapter 90 | 8101 to 8146 |
| `t42-ch91` | 66 | Chapter 91 | 8201 to 8287d |
| `t42-ch92` | 40 | Chapter 92 | 8301 to 8484 |
| `t42-ch93` | 12 | Chapter 93 | 8501 to 8541 |
| `t42-ch94` | 13 | Chapter 94 | 8621 to 8630 |
| `t42-ch96` | 31 | Chapter 96 | 8801 to 8871 |
| `t42-ch97` | 8 | Chapter 97 | 8901 to 8912 |
| `t42-ch98` | 9 | Chapter 98 | 9001 to 9009 |
| `t42-ch99` | 30 | Chapter 99 | 9101 to 9168 |
| `t42-ch100` | 13 | Chapter 100 | 9201 to 9213 |
| `t42-ch101` | 10 | Chapter 101 | 9301 to 9312 |
| `t42-ch102` | 5 | Chapter 102 | 9401 to 9522 |
| `t42-ch103` | 45 | Chapter 103 | 9601 to 9675 |
| `t42-ch104` | 8 | Chapter 104 | 9701 to 9708 |
| `t42-ch105` | 84 | Chapter 105 | 9801 to 9877 |
| `t42-ch106` | 26 | Chapter 106 | 9901 to 9926 |
| `t42-ch107` | 8 | Chapter 107 | 10001 to 10008 |
| `t42-ch108` | 92 | Chapter 108 | 10101 to 10270 |
| `t42-ch109` | 10 | Chapter 109 | 10301 to 10310 |
| `t42-ch109a` | 5 | Chapter 109A | 10341 to 10345 |
| `t42-ch109b` | 11 | Chapter 109B | 10361 to 10371 |
| `t42-ch110` | 14 | Chapter 110 | 10401 to 10414 |
| `t42-ch113` | 13 | Chapter 113 | 10701 to 10713 |
| `t42-ch114` | 16 | Chapter 114 | 10801 to 10851 |
| `t42-ch115` | 5 | Chapter 115 | 10901 to 10905 |
| `t42-ch116` | 18 | Chapter 116 | 11001 to 11050 |
| `t42-ch117` | 15 | Chapter 117 | 11101 to 11152 |
| `t42-ch118` | 15 | Chapter 118 | 11201 to 11294 |
| `t42-ch119` | 69 | Chapter 119 | 11301 to 11435 |
| `t42-ch120` | 5 | Chapter 120 | 11501 to 11505 |
| `t42-ch122` | 14 | Chapter 122 | 11701 to 11714 |
| `t42-ch123` | 14 | Chapter 123 | 11801 to 11851 |
| `t42-ch124` | 13 | Chapter 124 | 11901 to 11925 |
| `t42-ch125` | 7 | Chapter 125 | 12001 to 12007 |
| `t42-ch126` | 52 | Chapter 126 | 12101 to 12213 |
| `t42-ch127` | 27 | Chapter 127 | 12301 to 12377 |
| `t42-ch128` | 8 | Chapter 128 | 12401 to 12408 |
| `t42-ch129` | 118 | Chapter 129 | 12501 to 12682 |
| `t42-ch130` | 97 | Chapter 130 | 12701 to 12898a |
| `t42-ch131` | 12 | Chapter 131 | 12901 to 12912 |
| `t42-ch133` | 9 | Chapter 133 | 13101 to 13109 |
| `t42-ch134` | 145 | Chapter 134 | 13201 to 13574 |
| `t42-ch135` | 23 | Chapter 135 | 13601 to 13664 |
| `t42-ch137` | 16 | Chapter 137 | 14301 to 14336 |
| `t42-ch138` | 8 | Chapter 138 | 14401 to 14408 |
| `t42-ch139` | 5 | Chapter 139 | 14501 to 14505 |
| `t42-ch143` | 21 | Chapter 143 | 14901 to 14954 |
| `t42-ch144` | 48 | Chapter 144 | 15001 to 15115 |
| `t42-ch145` | 8 | Chapter 145 | 15201 to 15208 |
| `t42-ch148` | 7 | Chapter 148 | 15701 to 15707 |
| `t42-ch149` | 284 | Chapter 149 | 15801 to 16539 |
| `t42-ch152` | 142 | Chapter 152 | 17001 to 17392 |
| `t42-ch156` | 20 | Chapter 156 | 17901 to 17953 |
| `t42-ch157` | 44 | Chapter 157 | 18001 to 18122 |
| `t42-ch158` | 4 | Chapter 158 | 18201 to 18204 |
| `t42-ch159` | 44 | Chapter 159 | 18301 to 18445 |
| `t42-ch160` | 1 | Chapter 160 | 18501 to 18501 |
| `t42-ch161` | 23 | Chapter 161 | 18601 to 18655 |
| `t42-ch162` | 48 | Chapter 162 | 18701 to 18861 |
| `t42-ch163` | 145 | Chapter 163 | 18901 to 19351 |
| `t42-ch164` | 4 | Chapter 164 | 19401 to 19404 |
| `t42-ch165` | 9 | Chapter 165 | 19501 to 19531 |

`t42-ch6a-1`, `t42-ch6a-2` and `t42-ch6a-3` are the 513 sections of chapter 6A
that `t42-03` listed until 2026-12-16, and `t42-ch6a-4.json` is 27 sections
of chapter 6A that passed in no set on that day: 42 U.S.C. 203, which `t42-01`
and `held-1` held, and the 26 `t42-02` held. The four were built in a session
on 2026-12-16 like the sets of Title 5.

| Set | Sections | Passed the first review | Returned | Passed the second review | Held |
|---|---|---|---|---|---|
| `t42-ch6a-1` | 164 | 145 | 19 | 14 | 300d–72, 300e–6, 300g–3, 300h–2, 300j–19b |
| `t42-ch6a-2` | 213 | 190 | 23 | 19 | 300x–21, 300z, 300aa–15, 300ff–13 |
| `t42-ch6a-3` | 136 | 127 | 9 | 7 | 300gg–4, 300hh–10b |
| `t42-ch6a-4` | 27 | 12 | 15 | 11 | 247d–7e, 290aa, 296p, 297n |

The build was 540 attributions, 540 reviews, 66 returns and 65 second
reviews, answered by 161 `claude-opus-5-5` workers. The first review
confirmed every entry of 474 sections and returned 66 with 144 disputes and
117 missed changes. The return of 42 U.S.C. 300j–19b gave the answer it had,
so its second review is its first. 51 sections passed their second review,
the four sets have 525 layers and no `findings`, and 15 sections are held.
The 540 attribution requests are 1,541,408 words. Those of 42 U.S.C. 282, 246,
300ff–28, 290aa, 300gg–111 and 300g–1 are 27,557, 26,115, 22,704, 22,522,
20,733 and 20,692 words. A group of attribution requests or of returns held
at most 30,300 words, and a group of reviews at most 25,200. 42 U.S.C. 203
passed its first review: its marks of one letter are located by a `within`
that ends with the letter (ADR-0124).

`held-6.json` is the 15 sections those four held, with `"review": "informed"`
(ADR-0121) and a reader's findings for each. The run of 2026-12-16 read the
answers the four sets stored, sent each section back once with its findings,
and reviewed the answers with the findings: 15 returns and 15 reviews,
answered by 13 workers. The review confirmed every entry, and 15 passed.

The findings of twelve sections are the last review's. A mark leaves out
digits, letters or words the old and the new text share in 296p (three marks
for one, without "substance" and a comma), 300d–72 ("2025" and "2029"),
300g–3 (the "2" of "$25,000" twice, and "Notice of v" and "or exceedances" in
a heading) and 300hh–10b ("2026"). In 290aa and 300aa–15 a citation the note
gives in the Code's form as an Act's substitution ("subchapter XVII", "title
26") has that Act as its source. Marks are removed in 297n, 300e–6 and 300z:
a period that stood before the change, "loan or loan guarantee" where the Act
struck words and supplied none, and an "a" that two `ocr` texts alone show.
A comma is marked in 247d–7e and the letter "E" of a heading in 300h–2. In
300gg–4 an `errors` entry quotes "(j)", and a second entry, which the review
did not list, is the word "group" in subsection (j)(2)(C): the source writes
the second marker of footnote 1 there as `<sup>1</sup>` with no note beside
it, and the stream reads "group 1 health plan".

Two lists set the last review's findings aside. In 300j–19b three marks of
Pub. L. 117–58 stand apart ("feasible alternatives", "such as" and "; and"),
and the words between them stood before the change. In 300ff–13 "grant" for
"grants" leaves nothing to mark. In 300x–21 one mark is two as the review
says, and one stands whole against the review with its citation in the
Code's form, which the note gives as the Act's insertion.

`t42-ch21.json` is the 81 sections of chapter 21, Civil Rights, that `t42-06`
listed until 2026-12-16. It was built in a session that day like the four
sets of chapter 6A: 81 attributions, 81 reviews, 6 returns and 6 second
reviews, answered by 14 workers. The first review confirmed every entry of 75
sections and returned 6 with 9 disputes and 13 missed changes. 42 U.S.C.
2000e, 2000e–1 and 2000e–7 passed their second review, the set has 78 layers
and no `findings`, and 1997e, 2000e–4 and 2000e–5 are held. The 81
attribution requests are 73,861 words. 42 U.S.C. 1981 to 1983, 1985 to 1992
and 1994 have the Revised Statutes as their base (ADR-0110), and their
headings are the editors' with basis `form`.

`held-7.json` is the three sections `t42-ch21` held, with `"review":
"informed"` and a reader's findings for each: 3 returns and 3 reviews,
answered by 4 workers, and 3 passed. The findings of 2000e–4 and 2000e–5 are
the last review's. In 2000e–4 a mark leaves out a period that stood before
the change, two marks are "s and entities" where the note gives "such person
or entity" in the old words, and the comma after "judges" is a mark. In
2000e–5 "subchapter" in subsection (k) has basis `form` and no `orig`, since
the request holds no text of that subsection as enacted.

The request of 42 U.S.C. 1997e holds no text of Pub. L. 104–134, which
amended the section generally: the Statutes at Large site holds four sections
under `/us/pl/104/134/tI/s101`. The first review disputed the headings as
that Act's, and the second disputed them as the editors'. The findings give
the headings of section 803(d) of the Act's title VIII, read from the
Statutes at Large site at `/us/pl/104/134/tVIII/s803` (110 Stat. 1321–71):
the section's heading and those of subsections (a) to (g) are the Act's with
basis `statute`, "“Prisoner” defined" is the editors' where the Act has
"Definition", and six of the editors' citations have the Act's words as
their `orig`. With the ten sections of `demo-sections`, each of the 91
sections in force of chapter 21 has a layer.

`t42-03`, `t42-04`, `t42-ch7-1`, `t42-ch7-2` and `t42-ch7-3` are the 572
sections in force of chapter 7, Social Security, other than the 20 whose text
is over 12,000 words. `t42-ch7-1` to `t42-ch7-3` are the sections of
subchapters XI to XXI that `t42-04` and `t42-05` listed until 2026-12-17. The
five were built in a session on 2026-12-17 like the sets of chapter 6A.

| Set | Sections | Passed the first review | Returned | Passed the second review | Held |
|---|---|---|---|---|---|
| `t42-03` | 47 | 22 | 25 | 13 | 306, 403, 409, 410, 411, 415, 416, 418, 423, 424a, 425, 426–1 |
| `t42-04` | 149 | 110 | 39 | 33 | 603, 671, 672, 1104, 1201, 1203 |
| `t42-ch7-1` | 151 | 121 | 30 | 20 | 1308, 1320a–5, 1320a–7, 1320a–7a, 1320a–7d, 1322, 1352, 1382, 1382d, 1383c |
| `t42-ch7-2` | 124 | 80 | 44 | 28 | 1395c, 1395d, 1395f, 1395i, 1395i–4, 1395p, 1395r, 1395v, 1395w–3a, 1395w–112, 1395y, 1395aa, 1395cc, 1395dd, 1395ff, 1395bbb |
| `t42-ch7-3` | 101 | 81 | 20 | 13 | 1396r–5, 1396u–2, 1396u–7, 1397b, 1397ee, 1397ii, 1397jj |

The build was 572 attributions, 572 reviews, 158 returns and 158 second
reviews, answered by 421 `claude-opus-5-5` workers. The first review
confirmed every entry of 414 sections and returned 158 with 303 disputes and
319 missed changes. 107 sections passed their second review, the five sets
have 521 layers and no `findings`, and 51 sections are held. The 572
attribution requests are 3,763,148 words. Those of 42 U.S.C. 415, 403, 1395y,
1395cc, 1395f and 1396r–4 are 99,340, 64,036, 59,963, 59,554, 47,579 and
46,679 words. A group of attribution requests or of returns held at most
30,300 words and a group of reviews at most 25,200, and a request over the
limit was a group of its own.

`held-8.json` is the 51 sections those five held, with `"review": "informed"`
and a reader's findings for each: 51 returns and 51 reviews, answered by 67
workers. The review confirmed every entry of 45 sections, and held 42 U.S.C.
403, 410, 425, 1382, 1395y and 1395aa with 4 disputes and 8 missed changes.
`held-9.json` is those six, each with its findings of `held-8` and findings on
the review that held it: 6 returns and 6 reviews, answered by 11 workers. Five
passed, and the review held 42 U.S.C. 1395y with one dispute and one missed
change. `held-10.json` is 42 U.S.C. 1395y with its findings of `held-9` and one
more, 1 return and 1 review, and it passed. The run of each of the three read
the answers the five sets stored, so a section's return in `held-9` or
`held-10` starts from the answer its second review read. Each of the 572
sections has a layer.

The findings of 42 sections in `held-8` are the last review's. The findings
apply these rules to all 51:

- A Code citation, or "subchapter", in words an Act inserted or in a phrase an
  Act substituted for other words is the editors', with the Act's words as its
  `orig`, although a note quotes the words in the Code's form (1308, 1352,
  1382 and 1397ii among them). It is the Act's amendment, with the note as basis and no
  `orig`, where a note says the Act substituted one Code citation or Code word
  for another, and then only the part of the citation that changed is the
  Act's (1320a–7d, 1395f, 1395cc, 1396u–7).
- A number or a year takes the smallest run of digits that changed: "2" of
  "1992" (1395bbb), "86" of "1986" (1322), "7" and ".50" of "$37.50" (1203),
  "3" of "0.3" (1395f), "6" and "7" of "(16) and (17)" (1395aa, in `held-9`).
- Words that stood before and after a substitution are not the substituting
  Act's, at the edge of a mark or inside it (403, 411, 426–1, 672, 1104,
  1382d, 1395c, 1395d, 1395r and 1397b among them).
- A heading that differs from the Act's by a word has the editors as its base
  (410, 603, 1395i–4, 1397jj).
- Where a note names a provision of one Act that a second Act added to it, the
  source of the change is the first Act (1395v).

Nine lists set a finding of the last review aside. "65" in 306 is Pub. L.
89–97's on the statute text. 409 and 418 take no mark the review listed as
missed: "Commissioner of Social Security" in 409(k)(1) and (k)(2) is the
words of the provisions' base, and the comma in 418 stood in the words struck
and in the words inserted. In 410 a heading stays the editors', "subchapter"
stays the editors' and "of" stays Pub. L. 98–369's. A mark of 424a whose quote
begins with a space stands. In 1203 two marks of Pub. L. 103–66 stand apart,
and the words between them stood before the change. In 1308 seven marks and
eight places the review listed stay as they are: each is a Code citation or
"subchapter" in an Act's words. In 1320a–7d "or" is Pub. L. 105–277's and the
citation after it is the editors'. In 1395v the source of two changes stays
Pub. L. 100–360. The findings of 1352, 1383c, 1395bbb and 1397ii follow the
last review where the first review had found the opposite.

The findings `held-9` adds follow the review of `held-8`: four citations in
403 are the editors', a heading of 410 is the editors', "(a)" in 425 is Pub.
L. 96–265's, "(C)" in 1382(e)(1)(A) is Pub. L. 94–566's, a comma in 1395y is
Pub. L. 96–611's, and "6" and "7" of "(16) and (17)" in 1395aa(a) are Pub. L.
105–33's. They set aside its finding on the heading
"Maximum benefits" of 403(a): note N3.174 lists the changes Pub. L. 85–840
made, so the heading keeps the Act of Aug. 28, 1950. The finding `held-10`
adds is that review's: "s" of "subsections" in 1395y(b)(3)(C) is Pub. L.
103–432's.

`t42-ch21a.json` to `t42-ch157.json` are the 709 sections in force of 24
chapters: 21A to 21G, 45 (Fair Housing), 50 (National Flood Insurance), 55
(National Environmental Policy), 63 and 63A (lead-based paint), 65 (Noise
Control), 68 (Disaster Relief), 76 (Age Discrimination in Federally Assisted
Programs), 82 (Solid Waste Disposal), 86 (Earthquake Hazards Reduction), 103
(Comprehensive Environmental Response, Compensation, and Liability), 110
(Family Violence Prevention and Services), 114 (Protection and Advocacy for
Individuals with Mental Illness), 126 (Equal Opportunity for Individuals with
Disabilities), 133 (Pollution Prevention), 144 (Developmental Disabilities
Assistance and Bill of Rights) and 157 (Quality, Affordable Health Care for
All Americans). No section of them is over 12,000 words. They were built in a
session on 2026-12-19 like the sets of chapter 7.

| Set | Sections | Passed the first review | Returned | Passed the second review | Held |
|---|---|---|---|---|---|
| `t42-ch21a` | 6 | 6 | 0 | 0 | none |
| `t42-ch21b` | 5 | 5 | 0 | 0 | none |
| `t42-ch21c` | 6 | 6 | 0 | 0 | none |
| `t42-ch21d` | 4 | 4 | 0 | 0 | none |
| `t42-ch21e` | 4 | 4 | 0 | 0 | none |
| `t42-ch21f` | 12 | 12 | 0 | 0 | none |
| `t42-ch21g` | 7 | 6 | 1 | 1 | none |
| `t42-ch45` | 24 | 23 | 1 | 1 | none |
| `t42-ch50` | 74 | 63 | 11 | 10 | 4104 |
| `t42-ch55` | 59 | 56 | 3 | 2 | 4370m–1 |
| `t42-ch63` | 7 | 6 | 1 | 0 | 4822 |
| `t42-ch63a` | 15 | 15 | 0 | 0 | none |
| `t42-ch65` | 17 | 13 | 4 | 4 | none |
| `t42-ch68` | 106 | 103 | 3 | 2 | 5177 |
| `t42-ch76` | 8 | 7 | 1 | 0 | 6103 |
| `t42-ch82` | 115 | 97 | 18 | 14 | 6923, 6941, 6948, 6991b |
| `t42-ch86` | 12 | 8 | 4 | 2 | 7704, 7706 |
| `t42-ch103` | 45 | 32 | 13 | 9 | 9604, 9611, 9614, 9651 |
| `t42-ch110` | 14 | 14 | 0 | 0 | none |
| `t42-ch114` | 16 | 15 | 1 | 1 | none |
| `t42-ch126` | 52 | 47 | 5 | 5 | none |
| `t42-ch133` | 9 | 9 | 0 | 0 | none |
| `t42-ch144` | 48 | 45 | 3 | 3 | none |
| `t42-ch157` | 44 | 35 | 9 | 5 | 18042, 18052, 18054, 18071 |

The build was 709 attributions, 709 reviews, 78 returns and 78 second
reviews, answered by 94 `claude-opus-5-5` workers. The first review confirmed
every entry of 631 sections and returned 78 with 79 disputes and 96 missed
changes. 59 sections passed their second review, the 24 sets have 690 layers
and no `findings`, and 19 sections are held. The 709 attribution requests are
1,296,118 words. Those of 42 U.S.C. 9604, 7704, 9601 and 9607 are 21,912,
20,692, 19,299 and 17,351 words. A group held the requests of several sets.
It was packed to at most 45 requests and 45,000 words of attribution
requests, 44,000 of reviews or 60,000 of returns, and six small groups were
then added to others by hand.

`held-11.json` is the 19 sections those sets held, with `"review":
"informed"` and a reader's findings for each. The review confirmed every
entry of 17 and held 42 U.S.C. 6923 and 9611 with 12 disputes, each a
citation marked from its number or a designator marked without its
parentheses. `held-12.json` is those two, each with its findings of `held-11`
and findings on that review, and both passed. The findings of 17 sections in
`held-11` follow the last review. They apply these rules:

- A citation the editors rewrote is one run that begins with its first word,
  "section" or "Part", and its `orig` begins with the same word of the Act
  (6941, 9611, 9614, 18042, 18052, 18054, 18071, and 6923 in `held-12`).
- A designator an Act inserted is marked with its parentheses (4370m–1, and
  9611 in `held-12`).
- Words that stood before and after a substitution are not the substituting
  Act's: "The" and the period of a replaced sentence (4104), "under" (4822),
  "to States", "solid waste disposal" and "paragraph (1)" (6948), "Section"
  (7704), "Health" (6103).
- A Code citation, or "title 26", in words an Act inserted is the editors',
  with the Act's words as its `orig` (5177, 6991b).
- An `orig` is the Act's words where a note quotes the Code's earlier form
  with a citation in square brackets (6923).
- "and Technology" in 7706 is an editorial change under section 5115(c) of
  Pub. L. 100–418, on the statute text; note N3.34 records "Institute" for
  "Bureau" alone.

Two lists set a finding of the last review aside. The period at the end of
4822(c)(2) takes no mark: the words struck ended with a period too. Four
dates in 9604 are not `open`: the Acts' texts show each is the Act's own
word, and the four marks are removed.

The Statutes at Large site holds no Pub. L. 99–499, the Superfund Amendments
and Reauthorization Act of 1986, so 39 of the 45 requests of chapter 103 and
those of 42 U.S.C. 6926, 6928, 6939d, 6991b and 6991g have no text of that
Act. The findings of 9604, 9611 and 9614 give the Act's words from the
Statute Compilations on that site, where `/us/sComp/96/510` is the
Comprehensive Environmental Response, Compensation, and Liability Act of 1980
as amended. The request of 9604 has no text of Pub. L. 115–141, § 7, which
the note cites without its division, and the findings give it from
`/us/pl/115/141/dN/s7`.

`t42-ch103-2.json` is twelve sections that Pub. L. 99–499 added to that Act
and no later Act has amended: 42 U.S.C. 9616, 9617, 9618, 9624, 9625, 9626,
9661 and 9671 to 9675. Each passed in `t42-ch103` with the editors as the
base of its headings on the basis `form`. Its findings give the 61 headings
to Pub. L. 99–499 on the basis `statute`, with the compiled Act's words:
"SEC. 116. SCHEDULES." and "(a) Assessment and Listing of Facilities.—" for
the Code's "Schedules" and "Assessment and listing of facilities". Three
headings have a mark of the editors: "Section 6921(b)(3)(A)(i)" in 9625, and
"subchapter" for the Act's "title" twice in 9672. Six sections passed. The
review held 9616, 9617, 9618, 9625, 9626 and 9661 for 17 citations marked
from their numbers, and `t42-ch103-3.json` is those six with their findings
of `t42-ch103-2` and each citation's first word and `orig`; all six passed.
The two sets sort after `t42-ch103`, so their layers are the ones served. 42
U.S.C. 9662 is section 3 of Pub. L. 99–499 itself and keeps its layer of
`t42-ch103`.

The four sets were 39 returns and 39 reviews, answered by 9 workers. With
them each of the 709 sections has a layer, and so does every section in
force of chapters 21 to 21G.

`t42-ch85.json` and `t42-ch116.json` are chapter 85, Air Pollution Prevention
and Control (the Clean Air Act), 177 sections, and chapter 116, Emergency
Planning and Community Right-To-Know, 18 sections. They were built in a
session on 2026-12-23 by `claude-opus-5-6` workers on `attribute-4` and
`review-4` (ADR-0129), the first sets with that model and those prompts.

The build of chapter 85 was 177 attributions, 177 reviews, 7 returns and 7
second reviews, answered by 36 workers. Every attribution passed the check at
its first try. The first review confirmed every entry of 170 sections and
returned 42 U.S.C. 7414, 7506, 7511a, 7546, 7607, 7651g and 7671o with 4
disputes and 4 missed changes, and the 7 passed their second review. The
second reviews of 7651g and 7671o were made twice: the first reviewer had
opened the requests of their returns, which hold the first review's findings,
and a second reviewer who read the assigned files alone confirmed the same
entries. The 177 attribution requests are 630,041 words. Those of 42 U.S.C.
7521, 7410, 7403 and 7511a are 25,693, 22,646, 21,928 and 18,443 words.

Chapter 116 is title III of Pub. L. 99–499, which the Statutes at Large site
does not hold. Each of its 18 requests has its section of the Act from the
Statute Compilation at `/us/sComp/99/499`, labelled `compiled` (ADR-0130).
The build was 18 attributions and 18 reviews, answered by 2 workers, and the
review confirmed every entry. Neither set has `findings`, and none of their
195 sections is held.

The 107 other chapters after chapter 7 were built in the same session on
2026-12-23, by `claude-opus-5-6` workers on `attribute-4` and `review-4`, in
four groups. A group of workers held the requests of several sets, packed as
for the 24 sets of 2026-12-19.

`t42-ch8`, `t42-ch8a`, `t42-ch9`, `t42-ch37`, `t42-ch41`, `t42-ch44`,
`t42-ch49`, `t42-ch59`, `t42-ch69`, `t42-ch70`, `t42-ch89`, `t42-ch90`,
`t42-ch119`, `t42-ch120`, `t42-ch124`, `t42-ch130`, `t42-ch131`, `t42-ch135`
and `t42-ch165` are the 19 chapters on housing and community development,
541 sections. Chapter 8 is without 42 U.S.C. 1437f.

| Set | Sections | Passed the first review | Returned | Passed the second review | Held |
|---|---|---|---|---|---|
| `t42-ch8` | 65 | 64 | 1 | 1 | none |
| `t42-ch8a` | 49 | 45 | 4 | 4 | none |
| `t42-ch9` | 61 | 57 | 4 | 3 | 1501 |
| `t42-ch37` | 6 | 6 | 0 | 0 | none |
| `t42-ch41` | 11 | 11 | 0 | 0 | none |
| `t42-ch44` | 26 | 26 | 0 | 0 | none |
| `t42-ch49` | 11 | 11 | 0 | 0 | none |
| `t42-ch59` | 6 | 5 | 1 | 1 | none |
| `t42-ch69` | 26 | 23 | 3 | 3 | none |
| `t42-ch70` | 25 | 23 | 2 | 2 | none |
| `t42-ch89` | 13 | 13 | 0 | 0 | none |
| `t42-ch90` | 14 | 14 | 0 | 0 | none |
| `t42-ch119` | 69 | 68 | 1 | 1 | none |
| `t42-ch120` | 5 | 5 | 0 | 0 | none |
| `t42-ch124` | 13 | 13 | 0 | 0 | none |
| `t42-ch130` | 97 | 93 | 4 | 4 | none |
| `t42-ch131` | 12 | 12 | 0 | 0 | none |
| `t42-ch135` | 23 | 23 | 0 | 0 | none |
| `t42-ch165` | 9 | 9 | 0 | 0 | none |

The build was 541 attributions, 541 reviews, 20 returns and 20 second
reviews, answered by 85 workers. The first review confirmed every entry of
521 sections and returned 20 with 26 disputes and 25 missed changes. 19
passed their second review, and 42 U.S.C. 1501 was held on one dispute. The
541 attribution requests are 1,349,731 words. Those of 42 U.S.C. 1437d,
1437a, 5306 and 1485 are 44,849, 30,440, 28,511 and 28,027 words.

`held-13.json` is 42 U.S.C. 1501 with `"review": "informed"` and a reader's
findings, which follow the last review. Note N2.1 says the Act of Oct. 26,
1942, substituted words that begin "and officers of the Army" for
"(excluding officers)". The mark "and officers of the Army" is two marks,
"and" and "of the Army", and "officers" between them keeps the Act of June
28, 1940. The section passed.

`t42-ch13`, `t42-ch13a`, `t42-ch22`, `t42-ch34`, `t42-ch35`, `t42-ch42`,
`t42-ch43`, `t42-ch60`, `t42-ch66`, `t42-ch67`, `t42-ch102`, `t42-ch105`,
`t42-ch106`, `t42-ch115`, `t42-ch117`, `t42-ch118`, `t42-ch122`, `t42-ch123`,
`t42-ch127`, `t42-ch129`, `t42-ch138`, `t42-ch143`, `t42-ch156` and
`t42-ch158` are 24 chapters on nutrition, health and social programs, 708
sections. Chapter 13A is without 42 U.S.C. 1786.

| Set | Sections | Passed the first review | Returned | Passed the second review | Held |
|---|---|---|---|---|---|
| `t42-ch13` | 32 | 31 | 1 | 1 | none |
| `t42-ch13a` | 21 | 20 | 1 | 1 | none |
| `t42-ch22` | 13 | 13 | 0 | 0 | none |
| `t42-ch34` | 35 | 33 | 2 | 2 | none |
| `t42-ch35` | 117 | 111 | 6 | 6 | none |
| `t42-ch42` | 2 | 2 | 0 | 0 | none |
| `t42-ch43` | 24 | 20 | 4 | 4 | none |
| `t42-ch60` | 8 | 8 | 0 | 0 | none |
| `t42-ch66` | 51 | 46 | 5 | 5 | none |
| `t42-ch67` | 29 | 27 | 2 | 2 | none |
| `t42-ch102` | 5 | 5 | 0 | 0 | none |
| `t42-ch105` | 84 | 81 | 3 | 2 | 9877 |
| `t42-ch106` | 26 | 25 | 1 | 1 | none |
| `t42-ch115` | 5 | 5 | 0 | 0 | none |
| `t42-ch117` | 15 | 15 | 0 | 0 | none |
| `t42-ch118` | 15 | 15 | 0 | 0 | none |
| `t42-ch122` | 14 | 14 | 0 | 0 | none |
| `t42-ch123` | 14 | 14 | 0 | 0 | none |
| `t42-ch127` | 27 | 27 | 0 | 0 | none |
| `t42-ch129` | 118 | 111 | 7 | 7 | none |
| `t42-ch138` | 8 | 8 | 0 | 0 | none |
| `t42-ch143` | 21 | 21 | 0 | 0 | none |
| `t42-ch156` | 20 | 20 | 0 | 0 | none |
| `t42-ch158` | 4 | 4 | 0 | 0 | none |

The build was 708 attributions, 708 reviews, 32 returns and 32 second
reviews, answered by 107 workers. The first review confirmed every entry of
676 sections and returned 32 with 40 disputes and 7 missed changes. 31 passed
their second review, and 42 U.S.C. 9877 was held on two disputes and one
missed change. The 708 attribution requests are 1,846,329 words. Those of 42
U.S.C. 1766, 1758, 1761 and 3027 are 59,648, 52,569, 41,345 and 33,621 words.

`held-14.json` is 42 U.S.C. 9877 with `"review": "informed"` and a reader's
findings, which follow the last review. In the first "section 7801 of title
20" the number is two marks: "7", the amendment of Pub. L. 107–110 on note
N3.2, and "801", the editors' with `orig` "8101". In the second, "801" is
the editors' with `orig` "9101". The section passed.

`t42-ch16`, `t42-ch16b`, `t42-ch23`, `t42-ch24`, `t42-ch57`, `t42-ch71`,
`t42-ch73`, `t42-ch74`, `t42-ch77` to `t42-ch79`, `t42-ch81`, `t42-ch84`,
`t42-ch88`, `t42-ch91` to `t42-ch94`, `t42-ch96` to `t42-ch101`, `t42-ch104`,
`t42-ch108`, `t42-ch109`, `t42-ch109b`, `t42-ch125`, `t42-ch128`,
`t42-ch134`, `t42-ch137`, `t42-ch149`, `t42-ch152`, `t42-ch159` and
`t42-ch161` to `t42-ch163` are 38 chapters on energy and science, 2,113
sections. Chapter 77 is without 42 U.S.C. 6295.

| Set | Sections | Passed the first review | Returned | Passed the second review | Held |
|---|---|---|---|---|---|
| `t42-ch16` | 107 | 105 | 2 | 1 | 1864 |
| `t42-ch16b` | 3 | 3 | 0 | 0 | none |
| `t42-ch23` | 236 | 227 | 9 | 9 | none |
| `t42-ch24` | 52 | 52 | 0 | 0 | none |
| `t42-ch57` | 4 | 4 | 0 | 0 | none |
| `t42-ch71` | 18 | 16 | 2 | 2 | none |
| `t42-ch73` | 37 | 37 | 0 | 0 | none |
| `t42-ch74` | 20 | 20 | 0 | 0 | none |
| `t42-ch77` | 128 | 124 | 4 | 4 | none |
| `t42-ch78` | 8 | 8 | 0 | 0 | none |
| `t42-ch79` | 32 | 31 | 1 | 1 | none |
| `t42-ch81` | 38 | 35 | 3 | 3 | none |
| `t42-ch84` | 197 | 188 | 9 | 9 | none |
| `t42-ch88` | 18 | 17 | 1 | 1 | none |
| `t42-ch91` | 66 | 63 | 3 | 3 | none |
| `t42-ch92` | 40 | 39 | 1 | 1 | none |
| `t42-ch93` | 12 | 12 | 0 | 0 | none |
| `t42-ch94` | 13 | 12 | 1 | 1 | none |
| `t42-ch96` | 31 | 31 | 0 | 0 | none |
| `t42-ch97` | 8 | 8 | 0 | 0 | none |
| `t42-ch98` | 9 | 9 | 0 | 0 | none |
| `t42-ch99` | 30 | 30 | 0 | 0 | none |
| `t42-ch100` | 13 | 13 | 0 | 0 | none |
| `t42-ch101` | 10 | 10 | 0 | 0 | none |
| `t42-ch104` | 8 | 8 | 0 | 0 | none |
| `t42-ch108` | 92 | 89 | 3 | 2 | 10270 |
| `t42-ch109` | 10 | 10 | 0 | 0 | none |
| `t42-ch109b` | 11 | 11 | 0 | 0 | none |
| `t42-ch125` | 7 | 7 | 0 | 0 | none |
| `t42-ch128` | 8 | 8 | 0 | 0 | none |
| `t42-ch134` | 145 | 142 | 3 | 3 | none |
| `t42-ch137` | 16 | 15 | 1 | 1 | none |
| `t42-ch149` | 284 | 281 | 3 | 3 | none |
| `t42-ch152` | 142 | 141 | 1 | 1 | none |
| `t42-ch159` | 44 | 44 | 0 | 0 | none |
| `t42-ch161` | 23 | 23 | 0 | 0 | none |
| `t42-ch162` | 48 | 48 | 0 | 0 | none |
| `t42-ch163` | 145 | 144 | 1 | 1 | none |

The build was 2,113 attributions, 2,113 reviews, 48 returns and 47 second
reviews, answered by 191 workers. The first review confirmed every entry of
2,065 sections and returned 48 with 50 disputes and 16 missed changes. 46
passed their second review. The return of 42 U.S.C. 10270 left its answer as
it was, so its second review is the first review read again, and the section
was held; 42 U.S.C. 1864 was held on two disputes. The 2,113 attribution
requests are 3,002,067 words. Those of 42 U.S.C. 2210, 6291, 8253 and 6313
are 28,818, 24,593, 20,617 and 19,991 words.

`held-15.json` is those two sections with `"review": "informed"` and a
reader's findings, and both passed. The findings apply these rules:

- A heading that differs from the Act's by a word has the editors as its
  base: "Director of Foundation" for "Director of the Foundation" in both
  Acts (1864), and "Termination of Board" for "termination of the board"
  (10270). The findings of 10270 set the last review's finding aside.
- Where the editors dropped ", United States Code" after "title 5" and
  supplied no word, "title 5" is the Act's, and the mark of the words Pub. L.
  90–407 inserted runs through it (1864).

The Statutes at Large site answers 500 at every try for
`/us/pl/106/398/tX/s1087`, and the run reads that as no answer. A source
credit cites a provision of a law that enacts a bill by reference with
brackets, `Pub. L. 106–398, § 1 [div. C, title XXXVI, § 3602]`, and a packet
has no text for such a provision: its line reads "not in this law as
enacted". 35 sections of chapter 84 and 9 of chapter 23 have such a line,
for Pub. L. 106–377, 106–398 or 106–554. In the layers of the sections Pub.
L. 106–398 enacted (42 U.S.C. 7384 and those after it), a heading that is the
Act's has the basis `credit`, and an editorial mark with the basis `form` has
no `orig`.

`t42-ch11`, `t42-ch12`, `t42-ch15a`, `t42-ch18`, `t42-ch19b`, `t42-ch20a`,
`t42-ch25`, `t42-ch27`, `t42-ch31`, `t42-ch32`, `t42-ch38`, `t42-ch40`,
`t42-ch51`, `t42-ch53`, `t42-ch56`, `t42-ch61`, `t42-ch62`, `t42-ch80`,
`t42-ch107`, `t42-ch109a`, `t42-ch113`, `t42-ch139`, `t42-ch145`,
`t42-ch148`, `t42-ch160` and `t42-ch164` are the 26 other chapters, 314
sections.

| Set | Sections | Passed the first review | Returned | Passed the second review | Held |
|---|---|---|---|---|---|
| `t42-ch11` | 5 | 5 | 0 | 0 | none |
| `t42-ch12` | 13 | 13 | 0 | 0 | none |
| `t42-ch15a` | 11 | 11 | 0 | 0 | none |
| `t42-ch18` | 5 | 5 | 0 | 0 | none |
| `t42-ch19b` | 54 | 51 | 3 | 3 | none |
| `t42-ch20a` | 5 | 5 | 0 | 0 | none |
| `t42-ch25` | 1 | 1 | 0 | 0 | none |
| `t42-ch27` | 1 | 1 | 0 | 0 | none |
| `t42-ch31` | 3 | 3 | 0 | 0 | none |
| `t42-ch32` | 3 | 3 | 0 | 0 | none |
| `t42-ch38` | 58 | 57 | 1 | 1 | none |
| `t42-ch40` | 4 | 4 | 0 | 0 | none |
| `t42-ch51` | 7 | 6 | 1 | 1 | none |
| `t42-ch53` | 9 | 9 | 0 | 0 | none |
| `t42-ch56` | 5 | 4 | 1 | 1 | none |
| `t42-ch61` | 27 | 27 | 0 | 0 | none |
| `t42-ch62` | 28 | 28 | 0 | 0 | none |
| `t42-ch80` | 24 | 24 | 0 | 0 | none |
| `t42-ch107` | 8 | 8 | 0 | 0 | none |
| `t42-ch109a` | 5 | 5 | 0 | 0 | none |
| `t42-ch113` | 13 | 13 | 0 | 0 | none |
| `t42-ch139` | 5 | 5 | 0 | 0 | none |
| `t42-ch145` | 8 | 8 | 0 | 0 | none |
| `t42-ch148` | 7 | 7 | 0 | 0 | none |
| `t42-ch160` | 1 | 1 | 0 | 0 | none |
| `t42-ch164` | 4 | 4 | 0 | 0 | none |

The build was 314 attributions, 314 reviews, 6 returns and 6 second reviews,
answered by 23 workers. The first review confirmed every entry of 308
sections and returned 42 U.S.C. 1962c, 1962d, 1962d–5b, 3144, 4153 and 4374
with 5 disputes and 7 missed changes, and the 6 passed their second review.
The 314 attribution requests are 330,015 words. Those of 42 U.S.C. 3212,
1701, 1962d–5b and 4728 are 9,220, 7,589, 7,526 and 7,315 words. None of the
26 sets has `findings`.

With these sets 6,648 of the 6,673 sections in force of Title 42 have a
layer.

The parts leave out the ten sections `demo-sections` holds (42 U.S.C. 2000d to
2000d–7 and 2000e–2) and the 25 sections whose text is over 12,000 words, 20
of them in chapter 7: 42 U.S.C. 402, 405, 1383, 1395i–3, 1395l, 1395m, 1395u, 1395w–4, 1395w–23, 1395w–104, 1395x, 1395ss, 1395ww, 1396a, 1396b, 1396d, 1396n, 1396r, 1396r–8, 1397dd, 1437f, 1786, 6295, 7412 and 7545. An answer is at most
32,000 tokens (`MAX_TOKENS` in `provenance/attribute.py`).

`parts` in a descriptor is the most words of text one request holds (ADR-0132).
A section of the set with more words is cut between its provisions into parts,
and each part is a request of its own for the attribution, the return and the
review, named `t42-s402.p2of4`. A part's request holds the part's segments,
the paragraphs of the notes that bear on its provisions and the statute texts
those paragraphs cite. The run joins the parts' answers into one answer and
builds the section's layer from it. A section passes when every part passed.
A finding for a part is keyed by the citation and the part
(`"42 U.S.C. 1396a, part 1"`), and the descriptor of a held section has the
same `parts` value. `python -m provenance check-answer IDENTIFIER FILE --part N
--words LIMIT` checks a part's answer.

`t42-long-1.json`, `t42-long-2.json` and `t42-long-3.json` are the 25
sections of Title 42 whose text is over 12,000 words, each with `"parts":
6000`: 551,959 words of text in 117 parts. They were built in a session on
2026-12-23 by `claude-opus-5-6` workers on the fourth prompts, one request to
a worker.

`t42-long-1` is 42 U.S.C. 402, 405 and 1383 and the ten long sections of
Medicare, 65 parts. All 13 sections passed.

| Section | Words of text | Parts | Passed the first review | Passed the second review | Spans | Sources |
|---|---|---|---|---|---|---|
| 42 U.S.C. 402 | 21,288 | 4 | 2 | 2 | 2,177 | 58 |
| 42 U.S.C. 405 | 17,257 | 4 | 4 | 0 | 1,286 | 53 |
| 42 U.S.C. 1383 | 15,418 | 3 | 3 | 0 | 1,286 | 43 |
| 42 U.S.C. 1395i–3 | 12,011 | 3 | 3 | 0 | 512 | 16 |
| 42 U.S.C. 1395l | 33,601 | 6 | 4 | 2 | 2,446 | 63 |
| 42 U.S.C. 1395m | 31,858 | 6 | 5 | 1 | 1,889 | 43 |
| 42 U.S.C. 1395u | 15,422 | 3 | 1 | 2 | 1,144 | 45 |
| 42 U.S.C. 1395w–4 | 38,754 | 8 | 7 | 1 | 1,965 | 53 |
| 42 U.S.C. 1395w–23 | 13,876 | 3 | 3 | 0 | 986 | 18 |
| 42 U.S.C. 1395w–104 | 12,106 | 3 | 1 | 2 | 514 | 14 |
| 42 U.S.C. 1395x | 30,987 | 6 | 3 | 3 | 2,062 | 59 |
| 42 U.S.C. 1395ss | 17,593 | 4 | 4 | 0 | 890 | 21 |
| 42 U.S.C. 1395ww | 57,727 | 12 | 9 | 3 | 3,439 | 61 |

`t42-long-2` is the seven long sections of Medicaid and the State Children's
Health Insurance Program, 31 parts. Five sections passed. 42 U.S.C. 1396a,
part 1, and 1396b, part 3, were held after their second review, on one missed
change and one dispute.

| Section | Words of text | Parts | Passed the first review | Passed the second review | Spans | Sources |
|---|---|---|---|---|---|---|
| 42 U.S.C. 1396a | 43,324 | 8 | 6 | 1 (1 held) | 3,335 | 96 |
| 42 U.S.C. 1396b | 27,030 | 6 | 5 | 0 (1 held) | 1,648 | 71 |
| 42 U.S.C. 1396d | 13,244 | 3 | 3 | 0 | 1,349 | 65 |
| 42 U.S.C. 1396n | 14,038 | 3 | 2 | 1 | 725 | 29 |
| 42 U.S.C. 1396r | 16,984 | 5 | 3 | 2 | 839 | 20 |
| 42 U.S.C. 1396r–8 | 13,318 | 3 | 3 | 0 | 992 | 27 |
| 42 U.S.C. 1397dd | 12,341 | 3 | 2 | 1 | 766 | 23 |

`t42-long-3` is 42 U.S.C. 1437f, 1786, 6295, 7412 and 7545, 21 parts. All 5
sections passed.

| Section | Words of text | Parts | Passed the first review | Passed the second review | Spans | Sources |
|---|---|---|---|---|---|---|
| 42 U.S.C. 1437f | 20,639 | 4 | 3 | 1 | 812 | 55 |
| 42 U.S.C. 1786 | 17,870 | 4 | 3 | 1 | 917 | 45 |
| 42 U.S.C. 6295 | 17,813 | 4 | 4 | 0 | 694 | 17 |
| 42 U.S.C. 7412 | 20,957 | 5 | 5 | 0 | 575 | 9 |
| 42 U.S.C. 7545 | 16,503 | 4 | 4 | 0 | 847 | 10 |

`held-16.json` is 42 U.S.C. 1396a and 1396b, with `"parts": 6000`, `"review":
"informed"` and a reader's finding for each held part. The finding for 1396a,
part 1, adds the editors' mark “section 6” (`orig` “section 4”) at the start of
“section 682(e)(6) of this title” in subsection (a)(10)(A)(i)(I), where Pub. L.
100–485 supplied “82(e)(6)”. The finding for 1396b, part 3, gives Pub. L.
105–33 the run “,0” of “$1,000,000” in subsection (m)(2)(A)(iii) and leaves
“1” and “00,000” to Pub. L. 99–509, whose “$100,000” held them. The store
answered the 12 other parts, and the 2 returned parts passed the review that
read the findings.

The build was 117 attributions, 27 returns and 144 reviews. 92 parts passed
their first review, 23 their second and 2 on a reader's findings. Every
attribution passed the run's check, the parts of every section gave
the section one base, and no join had a finding. A part's attribution request
is 4,759 to 70,168 words, 3,271,184 in all; the 25 sections asked whole would
be 2,485,126 words, 33,522 to 239,899 a section. The 25 layers have 3,539,797
characters of text and 34,095 spans.
`docs/verification/layer-parts.json` has these figures by section and the
trial that came first: 42 U.S.C. 1758 and 1437d, which `t42-ch13` and `t42-ch8`
hold built whole, built again in two parts each, with 123,190 of 123,254
characters on the source they have in the layers built whole.

With these four sets every section in force of Title 42 has a layer: 6,673.

`t54.json` is the 366 sections in force of Title 54, National Park Service and
Related Programs, from 54 U.S.C. 100101 to 320303, listed by identifier. The
Code site serves the title at release point 119-134. It was built in a session
on 2026-12-23 by `claude-opus-5-6` workers on `attribute-5` and `review-5`
(ADR-0133), from packets read by the collector of ADR-0134: 366 attributions
and 366 reviews, and all 366 sections passed their first review. The
attribution requests are 236,472 words. The 366 layers have 3,784 spans:
3,184 `enacted`, 395 `editorial` and 205 `amendment`.

`t16-01.json` to `t16-11.json` are 4,457 sections in force of Title 16,
Conservation, from 16 U.S.C. 1a–7b to 8574, listed by identifier in the order
of the title's table of contents: 439, 458, 334, 449, 402, 452, 440, 440, 452,
451 and 140 sections. `t16-long.json` is 16 U.S.C. 1244 and 1274, whose texts
are over 12,000 words, asked at `"parts": 6000` in 3 and 7 parts (ADR-0132).
`demo-hand` holds 16 U.S.C. 1241, and 16 U.S.C. 616 is in no set: its source
credit, `(Apr. 12, 1926, § 1, ch. 117, 44 Stat. 242.)`, has no reference to a
law. The Code site serves the title at release point 119-154. The twelve sets
were built in a session on 2026-12-23 by `claude-opus-5-6` workers on
`attribute-5` and `review-5`, from packets the collector read four sections
at once (ADR-0135): 4,467 attributions, 60 returns and 4,527 reviews. 4,399
sections passed their first review and 56 their second, and 16 U.S.C. 430i,
460l–18, 515 and 1002 were held. The attribution requests are 5,489,610
words.

`held-17.json` is those 4 sections, each with a reader's findings and
`"review": "informed"` (ADR-0121): the 4 passed the review of their return on
the findings. With it 4,460 of the 4,461 sections in force of Title 16 have a
layer. The 4,459 layers of the thirteen sets have 81,040 spans: 41,085
`enacted`, 21,955 `editorial`, 16,858 `amendment`, 1,100
`editorial-under-law` and 42 `open`.

`t33-01.json` to `t33-04.json` are 1,320 sections in force of Title 33,
Navigation and Navigable Waters, from 33 U.S.C. 1 to 4282, listed by
identifier in the order of the title's table of contents: 404, 445, 456 and
15 sections. `t33-long.json` is 33 U.S.C. 1321 and 1322, whose texts are over
12,000 words, asked at `"parts": 6000` in 4 and 3 parts (ADR-0132). The Code
site serves the title at release point 119-121. The five sets were built in a
session on 2026-12-23 by `claude-opus-5-6` workers on `attribute-5` and
`review-5`: 1,327 attributions, 21 returns and 1,348 reviews. 1,301 sections
passed their first review and 17 their second, and 33 U.S.C. 449, 686, 893c
and 2315a were held. The attribution requests are 2,117,283 words.

`held-18.json` is those 4 sections, each with a reader's findings and
`"review": "informed"` (ADR-0121): the 4 passed the review of their return on
the findings. With it every section in force of Title 33 has a layer: 1,322.
The 1,322 layers of the six sets have 29,763 spans: 13,698 `enacted`, 9,229
`amendment`, 6,460 `editorial`, 366 `editorial-under-law` and 10 `open`.

`t43-01.json` to `t43-04.json` are the 1,184 sections in force of Title 43,
Public Lands, from 43 U.S.C. 2 to 3208, listed by identifier in the order of
the title's table of contents: 172, 447, 454 and 111 sections. The Code site
serves the title at release point 119-121. The four sets were built in a
session on 2026-12-23 by `claude-opus-5-6` workers on `attribute-5` and
`review-5`: 1,184 attributions, 7 returns and 1,191 reviews. 1,177 sections
passed their first review and 6 their second, and 43 U.S.C. 421c was held.
The attribution requests are 1,339,330 words.

`held-19.json` is that section, with a reader's finding and
`"review": "informed"` (ADR-0121): it passed the review of its return on the
finding. With it every section in force of Title 43 has a layer: 1,184. The
1,184 layers of the five sets have 18,047 spans: 8,915 `enacted`, 6,032
`editorial`, 2,797 `amendment`, 294 `editorial-under-law` and 9 `open`.

`t25-01.json` to `t25-03.json` are 1,182 sections in force of Title 25,
Indians, from 25 U.S.C. 1 to 5903, listed by identifier in the order of the
title's table of contents: 423, 450 and 309 sections. Two sections in force
are in no set. 25 U.S.C. 5807 has no source credit. The Code site serves 25
U.S.C. 5329 with no number, heading or text: its XML there is the section's
element with an empty `<section/>`, the source credit and the notes, where
OLRC's file of release point 119-121 has the section's text and, in it, one
`<section>` outside `quotedContent`. The Code site serves the title at
release point 119-121. The three sets were built in a session on 2026-12-23
by `claude-opus-5-6` workers on `attribute-5` and `review-5`: 1,182
attributions, 21 returns and 1,203 reviews. 1,161 sections passed their first
review and 18 their second, and 25 U.S.C. 1801, 2411 and 5346 were held. The
attribution requests are 1,476,991 words.

`held-20.json` is those 3 sections, each with a reader's findings and
`"review": "informed"` (ADR-0121): the 3 passed the review of their return on
the findings. With it 1,182 of the 1,184 sections in force of Title 25 have a
layer. The 1,182 layers of the four sets have 20,782 spans: 10,626 `enacted`,
5,677 `editorial`, 4,396 `amendment`, 77 `editorial-under-law` and 6 `open`.

`t21-01.json` and `t21-02.json` are 662 sections in force of Title 21, Food
and Drugs, from 21 U.S.C. 16 to 2404, listed by identifier in the order of
the title's table of contents: 429 and 233 sections. `t21-long.json` is 21
U.S.C. 355 and 360b, whose texts are over 12,000 words, asked at
`"parts": 6000` in 5 and 3 parts (ADR-0132). The Code site serves the title
at release point 119-138. The three sets were built in a session on
2026-12-23 and 2026-12-24 by `claude-opus-5-6` workers on `attribute-5` and
`review-5`: 670 attributions, 25 returns and 695 reviews. 639 sections
passed their first review and 22 their second, and 21 U.S.C. 360nn, 379j–42
and 392 were held. The attribution requests are 2,058,900 words.

`held-21.json` is those 3 sections, each with a reader's findings and
`"review": "informed"` (ADR-0121): the 3 passed the review of their return on
the findings. With it every section in force of Title 21 has a layer: 664.
The 664 layers of the four sets have 31,910 spans: 13,686 `enacted`, 11,182
`amendment`, 6,983 `editorial`, 53 `editorial-under-law` and 6 `open`.

`t20-01.json` to `t20-04.json` are 1,553 sections in force of Title 20,
Education, from 20 U.S.C. 41 to 10013, listed by identifier in the order of
the title's table of contents: 235, 452, 417 and 449 sections. Sections 1681
to 1689 are in `t20-ch38`. `t20-long.json` is 20 U.S.C. 1078 and 6311, whose
texts are over 12,000 words, asked at `"parts": 6000` in 4 and 3 parts
(ADR-0132). The Code site serves the title at release point 119-121. The five
sets were built in a session on 2026-12-24 by `claude-opus-5-6` workers on
`attribute-5` and `review-5`: 1,560 attributions, 43 returns and 1,603
reviews. 1,512 sections passed their first review and 39 their second, and
20 U.S.C. 76h, 927, 1066a and 1232g were held. The attribution requests are
3,444,476 words.

`held-22.json` is those 4 sections, each with a reader's findings and
`"review": "informed"` (ADR-0121): the 4 passed the review of their return on
the findings. With it and `t20-ch38` every section in force of Title 20 has a
layer: 1,564. The 1,555 layers of the six sets have 47,130 spans: 22,768
`enacted`, 14,462 `amendment`, 9,724 `editorial`, 162 `editorial-under-law`
and 14 `open`.

`t12-01.json` to `t12-04.json` are 1,675 sections in force of Title 12, Banks
and Banking, from 12 U.S.C. 1 to 5916, listed by identifier in the order of
the title's table of contents: 403, 392, 449 and 431 sections.
`t12-long.json` is the 10 sections whose texts are over 12,000 words, asked
at `"parts": 6000` in 35 parts (ADR-0132): 12 U.S.C. 1464, 1467a, 1786, 1787,
1818, 1821, 1843, 2277a–10c, 4617 and 5390. The Code site serves the title at
release point 119-121. The five sets were built in a session on 2026-12-24 by
`claude-opus-5-6` workers on `attribute-5` and `review-5`: 1,710
attributions, 77 returns and 1,787 reviews. 1,608 sections passed their first
review and 74 their second, and 12 U.S.C. 288, 1715l and 2132 were held. The
attribution requests are 5,244,927 words.

`held-23.json` is those 3 sections, each with a reader's findings and
`"review": "informed"` (ADR-0121): 288 and 2132 passed the review of their
return on the findings, and the review of 1715l listed one missed change.
`held-24.json` is 12 U.S.C. 1715l with findings that take in that review, and
it passed. With the two every section in force of Title 12 has a layer:
1,685. The 1,685 layers of the seven sets have 66,051 spans: 27,948
`enacted`, 25,569 `amendment`, 12,100 `editorial`, 317 `editorial-under-law`
and 117 `open`.

`t26-01.json` to `t26-05.json` are 1,889 sections in force of Title 26,
Internal Revenue Code, from 26 U.S.C. 1 to 9834, listed by identifier in the
order of the title's table of contents: 446, 457, 372, 459 and 155 sections.
`t26-long.json` is the 11 sections whose texts are over 12,000 words, asked
at `"parts": 6000` in 41 parts (ADR-0132): 26 U.S.C. 42, 72, 168, 170, 401,
414, 430, 432, 3121, 6103 and 7701. `t26-s7511.json` is 26 U.S.C. 7511, which
Pub. L. 119–161 added on Dec. 9, 2026. The Code site serves the title at
release point 119-162not155. The seven sets were built in a session on
2026-12-24 by `claude-opus-5-6` workers on `attribute-5` and `review-5`:
1,931 attributions, 71 returns and 2,002 reviews. 1,830 sections passed their
first review and 67 their second, and 26 U.S.C. 582, 860C, 1355 and 5207 were
held. The attribution requests are 13,120,668 words. No request has a text
of the Act of Aug. 16, 1954, ch. 736, which the Statutes at Large site does
not hold.

`held-25.json` is those 4 sections, each with a reader's findings and
`"review": "informed"` (ADR-0121): the 4 passed the review of their return on
the findings. The findings of 26 U.S.C. 5207 quote the section as Pub. L.
85–859 enacted it from the Statutes at Large site's page 72 Stat. 1361, which
the section's request does not hold. With it every section in force of Title
26 has a layer: 1,901. The 1,901 layers of the eight sets have 68,110 spans:
26,985 `enacted`, 38,706 `amendment`, 2,387 `editorial`, 18
`editorial-under-law` and 14 `open`.

`t15-01.json` to `t15-06.json` are 2,321 sections in force of Title 15,
Commerce and Trade, from 15 U.S.C. 7a to 9901, listed by identifier in the
order of the title's table of contents: 446, 456, 454, 454, 449 and 62
sections. They leave out 15 U.S.C. 1 to 7, which `demo-sections` holds, and
the sections of chapters 14A, 14B, 95 and 97 that `t15-sb` and `held-1` hold.
`t15-long.json` is 15 U.S.C. 78c, 636, 637 and 638, whose texts are over
12,000 words, and 644, which `t15-sb` held, asked at `"parts": 6000` in 23
parts (ADR-0132). The Code site serves the title at release point
119-162not155. The seven sets were built in a session on 2026-12-24 by
`claude-opus-5-6` workers on `attribute-5` and `review-5`: 2,344
attributions, 40 returns and 2,384 reviews. 2,281 sections passed their first
review, the 5 long sections passed theirs in every part, and 38 sections
passed their second; 15 U.S.C. 77c and 78f were held. The attribution
requests are 4,672,815 words.

`held-26.json` is those 2 sections, each with a reader's findings and
`"review": "informed"` (ADR-0121): the 2 passed the review of their return on
the findings. The findings of 15 U.S.C. 78f quote Pub. L. 106–554,
§ 1(a)(5) [title II, § 206(i), (k)(2), (l)], from 114 Stat. 2763A–433 and
2763A–434 on the Statutes at Large site, which the section's request does
not hold. With the eight sets every section in force of Title 15 has a
layer: 2,507. The 2,326 layers of the eight sets have 70,386 spans: 32,142
`enacted`, 21,743 `amendment`, 16,147 `editorial`, 350 `editorial-under-law`
and 4 `open`.

`t7-01.json` to `t7-06.json` are 2,462 sections in force of Title 7,
Agriculture, from 7 U.S.C. 1 to 9206, listed by identifier in the order of
the title's table of contents: 430, 438, 358, 455, 439 and 342 sections.
`t7-long.json` is 7 U.S.C. 2, 136w–8 and 1508, whose texts are over 12,000
words, asked at `"parts": 6000` in 11 parts (ADR-0132). The Code site serves
the title at release point 119-121. The seven sets were built in a session on
2026-12-24 by `claude-opus-5-6` workers on `attribute-5` and `review-5`:
2,473 attributions, 58 returns and 2,531 reviews. 2,405 sections passed their
first review and 53 their second, and the 3 long sections passed theirs in
every part; 7 U.S.C. 6f, 950bb, 1926 and 7508 were held. The attribution
requests are 4,910,675 words.

`held-27.json` is those 4 sections, each with a reader's findings and
`"review": "informed"` (ADR-0121): the 4 passed the review of their return on
the findings. The finding of 7 U.S.C. 6f sets the last review's finding
aside: Pub. L. 90–258 struck “section 4g of” and put no word in, and
“chapter” stays the editors' word for the 1936 Act's “Act”. With the eight
sets every section in force of Title 7 has a layer: 2,465. The layers have
72,757 spans: 30,167 `enacted`, 28,051 `amendment`, 14,431 `editorial`, 94
`editorial-under-law` and 14 `open`.

`t22-01.json` to `t22-07.json` are the 2,984 sections in force of Title 22,
Foreign Relations and Intercourse, from 22 U.S.C. 211a to 10817, listed by
identifier in the order of the title's table of contents: 452, 455, 425, 408,
452, 455 and 337 sections. The Code site serves the title at release point
119-138. The seven sets were built in a session on 2026-12-24 by
`claude-opus-5-6` workers on `attribute-5` and `review-5`: 2,990
attributions, 57 returns and 3,047 reviews. 2,928 sections passed their first
review and 50 their second; 22 U.S.C. 214, 1452, 2221, 2295b, 2370 and 4071d
were held. The attribution requests are 3,897,928 words. 22 U.S.C. 2021 to
2026 were attributed twice: the Statutes at Large site holds an Act of 72
Stat. 177 as Pub. L. 85–177, which their credits cite at 71 Stat. 453, and
the second requests have the credit's date for that law and no text of it
(ADR-0136).

`held-28.json` is those 6 sections, each with a reader's findings and
`"review": "informed"` (ADR-0121): the 6 passed the review of their return on
the findings. With the eight sets every section in force of Title 22 has a
layer: 2,984. The layers have 57,148 spans: 30,439 `enacted`, 14,274
`editorial`, 12,056 `amendment`, 265 `editorial-under-law` and 114 `open`.
56 of the `open` spans are words Ex. Ord. No. 12446 and No. 12289 put into
the Foreign Service Act's retirement sections (22 U.S.C. 4045, 4047, 4048,
4056, 4062 and 4066): the collector makes no source of an executive order.

`t11.json` is the 278 sections in force of Title 11, Bankruptcy, from
11 U.S.C. 101 to 1532, listed by identifier in the order of the title's table
of contents. The Code site serves the title at release point 119-142. The set
was built in a session on 2026-12-24 by `claude-opus-5-6` workers on
`attribute-5` and `review-5`, with the collector of ADR-0138: 246 of its
requests hold the text of the section as Pub. L. 95–598 or a later Act sets
it out. 275 sections passed their first review and 3 their second: 278
attributions, 3 returns and 281 reviews. The attribution requests are 578,667
words. The 278 layers have 5,041 spans: 2,503 `amendment`, 2,195 `enacted`,
342 `editorial` and 1 `open`.

`t28-01.json` and `t28-02.json` are the 766 sections in force of Title 28,
Judiciary and Judicial Procedure, from 28 U.S.C. 1 to 5001: 456 and 310
sections. The Code site serves the title at release point 119-149. The two
sets were built the same way on 2026-12-24: 766 attributions, 16 returns and
782 reviews. 750 sections passed their first review and 16 their second. 558
requests hold the text of the section as its own Act sets it out, 3 of them
found by the section's heading under another number (28 U.S.C. 172, 1917 and
1918). The attribution requests are 1,002,322 words. The 766 layers have
9,965 spans: 4,456 `amendment`, 4,389 `enacted`, 869 `editorial` and 251
`editorial-under-law`.

`t18-01.json` to `t18-03.json` are the 1,321 sections in force of Title 18,
Crimes and Criminal Procedure, from 18 U.S.C. 2 to 6005: 455, 452 and 414
sections. The Code site serves the title at release point 119-121. The three
sets were built the same way on 2026-12-24: 1,321 attributions, 27 returns
and 1,348 reviews. 1,294 sections passed their first review and 24 their
second, and 18 U.S.C. 112, 1116 and 2258A were held. 803 requests hold the
text of the section as its own Act sets it out, 7 of them found by the
section's heading under another number (18 U.S.C. 210, 211, 214, 215, 217,
603 and 607). The attribution requests are 2,162,717 words.

`held-29.json` is those 3 sections, each with a reader's findings and
`"review": "informed"` (ADR-0121): the 3 passed the review of their return on
the findings. With it every section in force of Title 18 has a layer: 1,321.
The layers have 21,641 spans: 9,992 `amendment`, 9,950 `enacted`, 1,595
`editorial`, 103 `editorial-under-law` and 1 `open`.

`t8-long.json` is 8 U.S.C. 1101, 1153, 1182 and 1184, and `t50-long.json` is
50 U.S.C. 4565, whose texts are over 12,000 words, asked at `"parts": 6000`
in 3, 3, 5, 2 and 3 parts (ADR-0132). The two sets were built in the session
of 2026-12-24: 16 attributions, 4 returns and 20 reviews. 12 parts passed
their first review and 4 their second (8 U.S.C. 1101, part 3, 8 U.S.C. 1182,
parts 1 and 3, and 50 U.S.C. 4565, part 2). The attribution requests are
372,308 words.

`t50-s3806.json` is 50 U.S.C. 3806, which `held-1` held on 2026-12-09. It was
attributed again on `attribute-5` and passed its first review.
`t25-s5329.json` is 25 U.S.C. 5329, whose text the Code site serves since the
pass of ADR-0137 ran on the box on 2026-12-24. It passed its first review.
`t5-s3108.json` and `t8-s1104.json` are 5 U.S.C. 3108 and 8 U.S.C. 1104,
whose credits print a public law as words (ADR-0139). Each passed its first
review, and `t8-s1104` sorts after `t8` and supplies the section. With these
six sets every section in force of Title 5 (1,127), Title 8 (286) and Title
50 (939) has a layer, and 1,183 of Title 25's 1,184: 25 U.S.C. 5807 has no
source credit. Their 9 layers have 4,277 spans: 2,951 `amendment`, 735
`editorial`, 588 `enacted` and 3 `editorial-under-law`.

`t23.json` is the 149 sections in force of Title 23, Highways, from
23 U.S.C. 101 to 611, listed by identifier in the order of the title's table
of contents. The Code site serves the title at release point 119-121. The set
was built in a session on 2026-12-30 by `claude-opus-5-6` workers on
`attribute-5` and `review-5`, with the collector of ADR-0142: 65 of its
requests hold the text of the section as its own Act sets it out, 43 of them
from Pub. L. 85–767. 147 sections passed their first review and 2 their
second (23 U.S.C. 140 and 515): 149 attributions, 2 returns and 151 reviews.
The attribution requests are 963,169 words. The 149 layers have 7,716 spans:
4,986 `amendment`, 2,560 `enacted` and 170 `editorial`.

`t46-01.json` to `t46-03.json` are the 1,004 sections in force of Title 46,
Shipping, from 46 U.S.C. 101 to 80509: 421 (46 U.S.C. 101 to 15109), 472
(30101 to 58109) and 111 (60101 to 80509). The Code site serves the title at
release point 119-121. The three sets were built the same way on 2026-12-30:
1,004 attributions, 7 returns and 1,011 reviews. 997 sections passed their
first review and 7 their second (46 U.S.C. 2116, 2306, 3205, 3318, 13107,
41104 and 53712). 821 requests hold the text of the section as its own Act
sets it out, 241 of them from section 1 of Pub. L. 98–89, which holds
subtitle II as quoted text. The attribution requests are 1,066,448 words.
The 1,004 layers have 13,036 spans: 7,611 `enacted`, 4,355 `amendment`, 1,057
`editorial`, 12 `editorial-under-law` and 1 `open`.

`t49-01.json` to `t49-04.json` are the 1,311 sections in force of Title 49,
Transportation, from 49 U.S.C. 101 to 80504: 399 (49 U.S.C. 101 to 16106), 376
(20101 to 33118), 452 (40101 to 50105) and 84 (60101 to 80504). The Code site
serves the title at release point 119-121. The four sets were built the same
way on 2026-12-30: 1,318 attributions (the 1,311 sections, and 7 again after a
change to the collector), 15 returns and 1,326 reviews. 1,296 sections passed
their first review and 15 their second (49 U.S.C. 115, 302, 521, 5108, 5116,
6304, 6305, 13102, 20133, 41743, 44501, 44904, 44939, 44942 and 48105). 990
requests hold the text of the section as its own Act sets it out: 676 from
Pub. L. 103–272 (587 under § 1(e) and 89 under § 1(d)), 185 from Pub. L.
104–88 and 47 from Pub. L. 97–449. The attribution requests are 2,730,842
words. The 1,311 layers have 27,742 spans: 15,304 `enacted`, 10,905
`amendment`, 1,511 `editorial` and 22 `editorial-under-law`.

`findings` in a descriptor maps a citation of the set to sentences that
someone who read that section wrote about its attribution. A run returns the
section once more with them and reviews what comes back (ADR-0106).

A set is built on the box with `bash deploy/layers-build.sh ID`, which copies
it to S3 and stages it (ADR-0105). `python -m provenance record --set ID
--store provenance/store --write` then reads the staged set from the site,
copies its manifest, report and layers into `provenance/store`, each compared
with its digest, and writes `published` into the descriptor here. The script
refuses a set whose descriptor has `published`.

`python -m provenance names --write` gives each law in the store's layers the
name the collector reads for it now, writes the sets that change, and records
each new manifest in its descriptor (ADR-0117). It was run on 2026-12-07 and
wrote 16 of the 19 sets.

`python -m provenance refresh --write` writes the sets named
`t{title}-r{release}` (ADR-0141). `t34-r119-154` would be the sections of
Title 34 that have a newer version at 119-154 with the material of the
version before: each of its layers is the earlier layer with the newer
version's `content_hash` and `release`, its descriptor has `"refresh":
{"title", "release", "carried": true}`, and its report has `"method":
"carried"` and the layer each section was carried from.
`t{title}-r{release}-new` and `-new-long` list the sections of the title that
wait to be built at that release point, changed or new there. Their
`refresh.sections` maps each identifier to its `content_hash` and the reason
it waits, and the `-new-long` set has `"parts": 6000`. A run writes them
again from what waits then. `python -m provenance refresh --build` builds
them, and records `refresh.built` and, where a section passed, `published`.

A descriptor with a `published` member is live on the site after the deploy
that carries it. The sync reads `provenance/store/` first and the S3 prefix
second, so every other set's files are in S3.
