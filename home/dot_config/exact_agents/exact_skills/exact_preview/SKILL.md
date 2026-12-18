---
name: preview
description: "Show live previews; screenshots only on request. Offer requested or open-ended design choices through a LAN gallery."
---

Default to a live preview of the actual app or page. A request to preview or
show the work does not by itself request alternatives, screenshots, or prototype
development.

Read [task-resources.md](../host-preflight/references/task-resources.md) before
creating resources or starting a server. It owns locations, ports, retention,
and cleanup.

## Before sharing any preview URL

Always verify the exact URL before handing it off, including when sharing it
again. This applies to apps, static pages, galleries, and hosted screenshots.

Run the server independently of the tool call and chat turn. Use a detached
session or service that survives both. A background command can stop when
the turn ends. Keep the server and its files available while the user needs them.

After the launch command returns, check in a separate call that the server is
still running. Open the exact LAN URL in a fresh browser tab, including its
route, query, and fragment. Use a separate LAN client when available. Follow
`browser` and `ux-verify` to check the current content, assets, and relevant
interactions. Reload before handoff to catch stale pages or a stopped server.
Neither a localhost check nor an HTTP status alone proves the preview works.

If a check fails, fix the cause, preserve the original URL when possible,
and repeat the checks. If verification remains blocked, report the blocker
and withhold the link.

## Live preview

Reuse a suitable running app server, or start the project's documented preview
or development server per `task-resources.md`. Choose the route that shows the work.

If the app cannot run here, use a faithful local HTML preview when practical
and label its limitations. If neither is possible, explain the blocker;
do not substitute unsolicited screenshots or a choice gallery.

Stop the server per `task-resources.md` once the user is done with the URL.

## Requested screenshots

Capture preview screenshots only when the user requests them.

This does not change screenshot evidence required by `ux-verify` for UI fixes.
Use the actual app at the requested viewport and state. Attach them natively when available;
otherwise serve them through HTTP.

## Choices

Offer alternatives when the user requests choices, options, or variants. Also
offer them for an open-ended visual design with no reference or set direction,
such as a new look, layout, icon, or slide style.

- Before the first round, list the hard constraints from the request and
  earlier feedback, such as "mobile layout is the default". Every variant must meet them.
- Build 3–4 variants per decision. Each differs on a named axis: layout,
  density, color, type, or motion. Name the axis in the option description.
- If the user gave no reference image or URL, ask for one in the message that
  shares the gallery. Do not wait for it.
- When the user rejects every option, change the axis for the next round
  instead of tweaking the rejected options. Ask one question about what fails
  in the message that shares that round.

Use `agent-preview` when those choices benefit from a browser gallery. Read
[choices.md](references/choices.md) for that gallery workflow. Prefer live
variants when interaction matters; the gallery's sandboxed HTML cannot run
the app.
