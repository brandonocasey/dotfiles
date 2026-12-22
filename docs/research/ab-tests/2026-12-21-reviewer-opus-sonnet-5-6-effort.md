# Reviewer model and effort A/B: Opus 5.6 vs Sonnet 5.6 at medium, high and xhigh

- Date: 2026-12-21  Session: 7726e7a0  Raw data: `~/.local/state/agents/answer-keys/review-ab5-opus-sonnet-56/` (harness scripts, 150 reviews, verdicts); answer keys at `~/.local/state/agents/answer-keys/review-inline-ab4/keys-real/r01..r25.json`

## Question
Which model and effort should the `reviewer` role use, on known bugs caught, other real defects found, false claims, cost and time. Repeats the [Oct 14 reviewer A/B](2026-10-14-reviewer-model-opus-vs-sonnet.md) on the 5.6 models and adds medium effort.

## Setup
- The 25 real bug-introducing commits (27 bugs) from Oct 14, 6 arms, 1 run per case per arm: 150 headless runs through agent-probe, 12 at a time in shuffled order.
- Each run used the deployed `reviewer` role, `reviewer-steps.md` and the review skill's prompt, with only model and effort changed. MCP connectors were off.
- Each clone held history only up to the bug commit. Answer keys, original repositories and past transcripts were blocked, and web tools were off.
- Grading 1: a blind Opus 5.6 judge (high effort) scored each review against the answer key (caught 1, partial 0.5).
- Grading 2: a blind Opus 5.6 judge and a blind Sonnet 5.6 judge (both high effort) each pooled the distinct defects per case, tried to refute each one, and set severity themselves.

## Results
| Arm | Known bugs (of 27) | High/medium defects, Opus judge (of 64) | High/medium defects, Sonnet judge (of 58) | Not real, Opus / Sonnet judge | Cost per review | Time |
|---|---|---|---|---|---|---|
| Sonnet xhigh | 21 (78%) | 60 | 56 | 14 / 7 | $0.61 | 2.8 min |
| Opus xhigh | 21.5 (80%) | 58 | 53 | 7 / 6 | $1.18 | 3.2 min |
| Sonnet high | 21 (78%) | 57 | 53 | 7 / 4 | $0.43 | 1.8 min |
| Opus high | 22 (81%) | 56 | 53 | 6 / 3 | $0.83 | 2.0 min |
| Opus medium | 19 (70%) | 53 | 49 | 1 / 1 | $0.68 | 1.7 min |
| Sonnet medium | 21.5 (80%) | 52 | 52 | 7 / 3 | $0.33 | 1.3 min |

- Difference from Opus xhigh, paired bootstrap 95% CI. Known bugs: Opus high +0.5 (-1.5 to 3), Sonnet xhigh -0.5 (-2 to 1), Sonnet high -0.5 (-2.5 to 1), Sonnet medium 0 (-2 to 2), Opus medium -2.5 (-5 to -0.5).
- High/medium defects, Opus judge then Sonnet judge: Sonnet xhigh +2 (-3 to 7) and +3 (-2 to 8); Sonnet high -1 (-8 to 6) and 0 (-6 to 6); Opus high -2 (-7 to 2) and 0; Opus medium -5 (-11 to 0) and -4 (-10 to 1); Sonnet medium -6 (-12 to -1) and -1 (-5 to 2).
- Every arm missed r13 and r25. Only r10, r12, r14, r19, r20 and r21 separated the arms.
- Output tokens per review: Opus 8.3k, 10.8k and 19.1k at medium, high and xhigh; Sonnet 8.5k, 13.3k and 22.8k.
- Cost: reviews $101.57, grading 1 $10.68, grading 2 $19.43; about $132 in total.

## Validity
- One run per case per arm. The top four arms are within noise of each other.
- The cases were not chosen to cover auth, payments, migrations or other `high` tier changes.
- Not comparable with the 91% for Opus 5.5 xhigh on Oct 14: the review steps, blocking and grading changed, and Opus 5.5 was not rerun.
- The network block was partial. Package registries and raw.githubusercontent.com stayed reachable, and some runs read dependency source. No run fetched the project under review, and no fix commit or fix title appears in any transcript.
- Grading 1 called only 2 findings wrong and kept each review's own severity, so grading 2 replaced its counts of other findings.
- The pool holds only defects that at least one arm reported, plus the known bugs.

## Decision
Sonnet xhigh reviews every change. The Opus override for the `high` risk tier is removed.

## Commits
- `ac0ef59a dx(claude): route reviews by risk` (baseline: Opus xhigh for `high`, Sonnet xhigh for `low` and `medium`)
- `67405fe7 dx(review): use sonnet xhigh at every risk tier`
