# News bay (classical and ballet music): choosing a provider (2026-12-21)

The bay `news_music` is reserved and not connected (`searchbay.js`, `netsearch.js`). This note compares ways to fill it. I could not open the publishers' pages from this environment, so everything below comes from web-search summaries and must be checked on each publisher's own terms page before use.

## What a news item may contain
Title, source name, date and a link out to the publisher. No article body, no images, no summaries copied from the publisher. That is the smallest use, and it keeps the browser a pointer, not a republisher.

## Options
| | Option | Who fetches | Licensing | Cost / effort | Main risk |
|---|---|---|---|---|---|
| A | **Player's own feeds**: each player adds feed URLs they choose; their own device fetches them (like an RSS reader) | the player | each feed's own terms, between the player and the publisher; the operator never fetches or stores content | low | browsers block most cross-site feed requests (needs a small local helper or the desktop app); players must find feeds |
| B | **Original editorial notes**: our own short items in our own words, each linking to the source | the operator writes | our text; sources only linked | an editor's time | slow, and "latest" depends on a person |
| C | **Licensed provider or official API** under an agreement | the operator | a signed agreement or an API key with terms | negotiation and possibly fees | needs a contact, a contract and a key (the operator would then hold a key, unlike the player-keys rule used so far) |

## Candidates seen in search (publisher terms NOT checked)
Classical: Slipped Disc, Gramophone, Classical Music (classical-music.com), The Guardian classical section, Musical America, NPR Music. Ballet and dance: The Guardian ballet section, Ballet News (balletnews.co.uk), SCMP ballet, Classical Ballet News (its policy page discusses fair use but gives no licence for reuse).
Known terms: NPR's rights page says its RSS feeds may be used for **personal, noncommercial** purposes (and limited noncommercial use by some non-profits), other uses need its permissions coordinator; an NPR ballet feed carries "For Personal Use Only". Nothing else was confirmed.
Japanese-language sources were not researched.

## Recommendation
Start with **A**, link-out only, off until the player turns each feed on, with the feed's terms status recorded (`unchecked`, `personal use`, `licensed`). It matches how keys are handled everywhere else here (the player holds their own, the operator holds none) and needs no agreement. Add **B** for a small hand-written "this week" note if you want an editorial voice, and keep **C** for later if the product becomes commercial and one provider is wanted.
Do not use NPR feeds in a product that sells slots (a commercial use) without its permission.

## What I need from you
1. Is the Sonnet browser, with its paid slots, a commercial service for this purpose? That decides whether "personal use" feeds are usable at all.
2. Option A, B, C, or A + B.
3. Language and region: Japanese sources, English ones, or both; any publisher you already trust.

## Decision (2026-12-21)
Option A. Travel records and music articles first. Built: `desktop/sonnet/newsbay.js` and the page `sonnet://news/`: feeds the player adds (https only; URLs with credentials or secret-looking query names are refused and not stored), nothing fetched on load, one request per feed per 15 minutes, headline and link only, text shown as text, topic ranking (travel and music first, newest first), a paste box for browsers that block feed requests, and a per-feed note of the terms the player checked. No default feeds. `news_music` in `searchbay.js` stays reserved for a licensed provider (option C).
Not decided or not built: option B (hand-written editorial notes), a local helper to get around browser blocking, Japanese-language sources.
