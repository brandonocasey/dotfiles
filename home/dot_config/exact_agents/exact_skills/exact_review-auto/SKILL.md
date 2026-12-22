---
name: review-auto
description: "Review and fix an MR/PR, then approve and merge it when no blocking finding remains; review plus --fix --approve --merge. Invoke only when the user explicitly asks for review-auto."
---

Run the [review](../review/SKILL.md) skill with `--fix --approve --merge` added to the
user's arguments (with `--land`, only `--fix`). Read and follow that skill once. `--fix` runs its fix loop.
Preserve the user's target and every other flag, such as `--no-test`.

Without `--land`, invoking this skill is the user's request to fix, approve, and merge the target.
These flags turn on review's **Full auto** in
[approve-merge.md](../review/references/approve-merge.md): formal approval, no
high-risk question, and rebase with force-push.
Review step 7 owns the gate, head re-check, approval rules, and merge watch.
Blocking findings or a local target stop approval and merge.

Optional flags, not passed to review:

- `--ship`: before the review, run the [shipit](../shipit/SKILL.md) skill on the target,
  so the review targets the MR/PR it opens. The flag is the push authorization shipit
  needs.
- `--land`: after the review and its fix loop, run the [land](../land/SKILL.md) skill
  on the target, only when the **Gate** in approve-merge.md passes; otherwise name the
  blocking findings and stop. The flag is the request to land. Do not pass `--approve` or `--merge`
  to review: they need an MR/PR.

Use at most one of them. With both, ask which one and stop.
