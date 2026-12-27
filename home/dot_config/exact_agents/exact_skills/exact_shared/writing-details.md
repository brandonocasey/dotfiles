# Conditional writing rules

- Link every web resource (also doc pages and previews) referred to by ID, title, or phrase (“the doc”), as label then raw URL. In tables, put the URL in the row. Local references use `path:line`; commits use sha. In each turn's final reply, give the URL of each web resource mentioned. The main writing rules cover MRs, PRs, and tickets; for pipelines and CI jobs, see [reply formats](reply-formats.md).
- For “eli5”, follow the explanation guidance in [public-writing.md](public-writing.md): plain words, real events in order, then their effect in one sentence.
- Before multi-step status updates, change recaps, or tracking work with 3+ deliverable steps or work spanning turns, read [work-output.md](work-output.md). Sub-agent handbacks skip it unless requested.
- Before PR descriptions, read [shipit/SKILL.md](../shipit/SKILL.md) step 3; review comments, [output.md](../review/references/output.md); tickets, `ticket`; documentation, `write-docs`. Repository templates win.
- Documentation, commit messages, MR/PR text, review and MR/PR comments, ticket text, and code comments follow [public-writing.md](public-writing.md).
- Plans, reports, findings, drafts, and option sets over about 20 lines, or that I will likely revise or approve, go to a file under `agents/output/<task>/`, per [reply formats](reply-formats.md). Write each once, then fix it with targeted edits. In chat, print the full text once written, and each changed part in full after an edit; give the file path only for my edits. Text I must copy follows [copyable-output.md](../host-preflight/references/copyable-output.md). Short one-off output stays in chat only. Task cleanup skips the file, a session-end hook deletes it after 7 days untouched, and the session log keeps its writes and edits. Copy it to a kept path only when I ask.
- Drafts (messages, tickets, replies): verify each claim first, leave no TODO placeholders, and label unverified items. Keep messages and replies as short as their point allows; ticket descriptions follow `ticket`.

## Technical choices

- For technical choices, show one real example before asking me to decide. State what I gain and give up. Put technical names last.
