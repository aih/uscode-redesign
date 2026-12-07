---
layout: ../../layouts/GuideLayout.astro
title: What this site is
order: 1
summary: A reader for the United States Code where every provision has an address, at every point in time it has existed.
covers:
  routes: ["/app/", "/app/about", "/app/demo"]
  adrs: [37, 38, 65, 69, 73, 98, 99, 118]
---

This is a conceptual redesign of the [Office of the Law Revision Counsel](https://uscode.house.gov/)'s
United States Code website, built from official USLM downloads.

This site is not an official publication of the United States government. If you need the official text, or the official
currency of a title, go to [uscode.house.gov](https://uscode.house.gov/).  Each U.S. Code section on this site links to the source and identifies the release point it came from.

## Addresses

The site is built on an API that associates a url address to each legal citation. For example, section 45f of Title 16 is at `/us/usc/t16/s45f`,
and subsection (c)(5) of it is at `/us/usc/t16/s45f/c/5`. That path follows the official `@identifier` scheme in USLM.

The site and its API also allow you to trace the history of a provision. The
Code is republished in full at each **release point**, named for the last public law it includes.
Add `?release=` or `?date=` to any address and you get that provision as it stood then, rather than
as it stands now.

## Fallbacks

A url for a provision that has never existed in the U.S. Code, or did not yet exist at the release point asked for, returns a response showing that the provision does not exist. (A provision that existed at an earlier release point and does not at this one is shown from the last release point that contains it, with a warning — see chapter 3.) Below that it offers the nearest address, hierarchically — a section that is not there suggests its title; a bad subsection of a real section suggests the
parent section.

```scenario
id: notfound-offers-the-way-back
title: A section that does not exist offers the title it would be in
steps:
  - goto: /app/us/usc/t16/s99999
  - expect: { selector: ".lede", contains: "nothing at /us/usc/t16/s99999" }
  - expect: { selector: ".deadend__step--last a", contains: "Title 16" }
```

Appendix titles are an edge case. For example, `5 U.S.C. App. 3` parses to `/us/usc/t5a/s3`, and the
Office of the Law Revision Counsel does not publish these as such: appendix provisions are filed under
the law that enacted them, at addresses like `/us/usc/t5a/pl/92/463/s1` or
`/us/usc/t50a/act/1917-05-18/ch15/s212`. This site does yet translate one form into the other.

## Addresses with no page

An address under `/app` that is not a page of this site answers 404. The page names the address and
offers:

- **Did you mean**: up to three addresses near it. An address that contains a title segment is read as
  a citation (`/app/usc/t16/s45f` offers `/app/us/usc/t16/s45f`); otherwise the site's pages spelled
  most like it (`/app/abuot` offers `/app/about`).
- **Look up**: the address's words sent to the search box, which goes to a citation it recognises and
  searches the Code for anything else.
- **Pages on this site**: the sections of the site.

An address that differs from a page only in letter case or a trailing slash goes straight to that page
(`/app/About` → `/app/about`). In a browser, an address outside `/app` and `/api` goes to the same
address under `/app` (`/about` → `/app/about`); other clients get the API's JSON 404.

```scenario
id: notfound-did-you-mean
title: A misspelt page offers the page it is closest to
steps:
  - goto: /app/abuot
  - expect: { selector: ".lede", contains: "There is no page at /app/abuot" }
  - expect: { selector: ".notfound__list--near a", contains: "/app/about" }
  - click: ".notfound__list--near a"
  - expect: { url: "/app/about" }
```

```scenario
id: notfound-case-redirect
title: A page in the wrong letter case goes to the page
steps:
  - goto: /app/About
  - expect: { url: "/app/about" }
```

## Landing page

The landing or front page lists the titles that are loaded, and how many release points each one is held at.

```scenario
id: front-page-titles
title: Open a title from the front page
demo: true
demoOrder: 10
steps:
  - goto: /app/
    caption: Every provision of the US Code has an address — at every point in time it has existed.
  - expect: { selector: ".toc", contains: "Title 16" }
    caption: The front page lists the titles that are loaded.
```

A title enacted as positive law has an asterisk after its number. The legend between the list's
heading and the list reads "\* This title has been enacted as positive law. However, any Appendix to
this title has not been enacted as part of the title." A screen reader reads "(enacted as positive
law)" after a marked title's number. The flag comes from the title's newest loaded file. The legend is
shown only when a title in the list is marked.

```scenario
id: front-page-positive-law
title: A title enacted as positive law is marked with an asterisk
data: corpus
steps:
  - goto: /app/
  - expect: { selector: "[data-positive-law-legend]", contains: "This title has been enacted as positive law." }
  - expect: { selector: ".toc li:first-child[data-positive-law] .toc__num", contains: "Title 1*" }
```

The **Titles** menu at the top of every page lists a few selected titles and ends
with **All titles**, which goes to this page.

```scenario
id: titles-menu-to-front-page
title: Reach the title list from any page
steps:
  - goto: /app/us/usc/t16/s45f
  - click: .navdrop--titles > summary
    caption: Titles opens a short list over the page.
  - click: .navdrop__item--all
    caption: All titles goes to the front page.
  - expect: { selector: ".toc", contains: "Title 16" }
```

## Inactive features

Two features described in this guide are currently inactive: **accounts** and **bulk downloads**.
Their controls are still visible on the page to explain their intended functionality — see
[Accounts and watchlists](/app/guide/07-accounts).

## Automated access

`robots.txt` is `Disallow: /` for every agent except Googlebot and Bingbot, which may fetch the
front page, the [About page](/app/about), this guide and the list of titles. Those pages are listed
in `/sitemap.xml`. Every other page is disallowed to them as well.

The address space is large. Every section can be requested at each of 382 release points, which is
about 25 million reader pages, and every provision also answers to a guid, of which there are
96,185,732. A crawler following those links does not run out of pages to fetch.

An agent that identifies itself as a crawler receives `403` on every path other than `robots.txt`
and `sitemap.xml`, on the reader and the API alike. A request from an address in Google's or Bing's
published crawler ranges, for a page in the sitemap, is served. The match is on the User-Agent, so a client that does not announce
itself as a crawler is unaffected.

Two crawlers have been blocked this way after ignoring `robots.txt`:

| Agent | What it did |
|---|---|
| `meta-externalagent` (Meta) | Requested `robots.txt` 21 times in 24 hours and crawled the `?release=` axis anyway — 7,155 requests in one hour, from about 60 addresses |
| `ClaudeBot`, `GPTBot` | Crawled the same axis before any `robots.txt` existed; both stopped when one was published |

Scripted use of the API is unaffected. [The API](/app/guide/08-api) documents the per-caller rate
limits that apply there.

```scenario
id: robots-disallows-everything
title: robots.txt asks every agent not to crawl the site, and names the sitemap
steps:
  - goto: /robots.txt
  - expect: { selector: "body", contains: "Disallow: /" }
  - expect: { selector: "body", contains: "Sitemap: " }
```

## The corpus as a dataset

The parsed corpus is published as a Hugging Face dataset at
[dreamproit/uscode](https://huggingface.co/datasets/dreamproit/uscode), in two configurations:
`current` — one row per section, carrying the text in force at the newest release point — and
`versions` — one row per distinct text a section has had, with the release points it was in
force. Each row carries the section's plain text, its verbatim USLM XML, its citation, its place
in the Code's hierarchy, and its release-point metadata. The dataset is refreshed when OLRC
publishes a new release point; the dataset card documents every field. The
[About page](/app/about) describes it and shows how to load it.

```scenario
id: about-names-the-dataset
title: The About page describes the Hugging Face dataset
steps:
  - goto: /app/about
  - expect: { selector: "main", contains: "dreamproit/uscode" }
```

## Video demonstration

There is a [demo video](/app/demo) of the site — a citation, a release point, a version
history, a redline, the search box, the copy control and a hover preview. It is recorded from this
guide: each scene is one of the walkthroughs below, and the captions are drawn from the guide.

```scenario
id: demo-page
title: The demo video is on the site
steps:
  - goto: /app/demo
  - expect: { selector: "video", visible: true }
```

## About this guide

Each feature in these chapters carries a **“How this is verified”** box listing the
steps that demonstrate it. Those steps run as Playwright tests on every push, and the ones marked
*in the demo video* are also the script the demo recording follows.

```scenario
id: about-disclaimer
title: The site says plainly that it is not official
steps:
  - goto: /app/about
  - expect:
      selector: main
      contains: not an official publication of the United States government
```