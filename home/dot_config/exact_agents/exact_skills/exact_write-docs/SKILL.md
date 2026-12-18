---
name: write-docs
description: "Create or edit documentation, one page at a time, using Diátaxis modes."
---

- Structure docs by [Diátaxis](https://diataxis.fr/): every page serves exactly one
  mode: tutorial (learning by doing), how-to (working task), reference (working
  facts), or explanation (learning background). Map an existing repo's folders onto
  those modes; in a new docs tree, name the folders after them.
- When a section drifts into another mode, move it to the owning page and leave a
  one-line link both ways. Do not duplicate content across pages.
- Improve docs one page, one flaw at a time; do not plan a whole-docs restructure.
- Docs must be useful at every state: no "coming soon" stubs, and don't hold back a
  page because it isn't finished.
- Each paragraph covers one idea in at most four sentences. Apply
  [public-writing.md](../shared/public-writing.md) and repository templates. Skip the
  main rules' heading minimum: a short page keeps its headings.
- Before the reader pass, check links, file paths, and command names on the changed pages, and report each broken one as `page:line`. Run the check through a `cheap` agent that edits nothing when it would take three or more turns, else yourself. A sub-agent cannot spawn `cheap`: run this check inline instead.
- After writing or changing a tutorial or how-to, run a reader pass: a fresh `tester`
  given only the page paths, no diff or intent. Tell it to follow every step exactly
  without guessing or reading code, to work in a scratch directory with `HOME` set
  inside it, and to report each failing or confusing step as step, expected, and
  actual. Fix its findings, then rerun once. A sub-agent cannot spawn the tester:
  list the pages that need the pass in its result instead, and the spawning
  session runs the pass on that list.
