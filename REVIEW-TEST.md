# Do two fresh reviewers catch errors the code misses?

## Plan recorded before the first model call

Compare the existing media and lettering checks with visual review of the same
six-second men's World Cup race. Make 12 pairs with distinct two-line openings.
Each pair shares one intended caption track and winner table. Encode one clean
copy and one with a single change. Keep the intended text unchanged in the
request. As in the demo, lettering gets the actual ASS track. Check decoded
output and labels before scoring. Do not tune prompts, labels or sampling to
the answers.

| Pair | Change to the second copy | Expected code coverage |
|---|---|---|
| 01 | Black picture for the first 0.30 s | Blank start |
| 02 | Remove sound throughout | Missing audio |
| 03 | Move all captions into the bottom fifth | Placement |
| 04 | Darken all captions to nearly match the background | Contrast |
| 05 | Name Brazil as 1974 winner instead of Germany | None |
| 06 | Spell Brazil as Brazill in the final caption | None |
| 07 | Say six wins instead of five at 4 s | None |
| 08 | Display 1958 instead of 1998 at 3.30 s | None |
| 09 | Place the 2 s caption across the leading row | None |
| 10 | Hold the 1986 picture from 2.60 until 3.90 s | None |
| 11 | Show Brazil's final numeric total as 4 beside five blocks | None |
| 12 | Name Spain as 2014 winner instead of Germany at 4.50 s | None |

Each trial uses two parallel fresh Claude Code calls to `claude-sonnet-5-6`.
Each gets only the same brief, pass rules, time-coded expected captions,
year/winner data and frames at 0.2, 0.8, 1.7, 2.6, 3.5, 4.7 and 5.6 seconds.
No audio, path, label, builder notes, code verdict or other review goes to the
model. The audio case tests a known blind spot. Use three rounds of all pairs,
alternating which copy goes first. Stop starting trials once reported CLI
list price exceeds $8, including the agent demo. Finish any pair of calls
already running. Stop on unavailable accounting or systemic CLI errors.

Score four arms on the same completed trials. Code blocks on either code
failure, one reviewer uses the first assigned slot, two block on either
reviewer, combined blocks on any of the four. Reuse deterministic code
results across rounds. Count blocks on bad videos and false blocks on clean
ones separately (up to 36 each per arm). These are repeated decisions on
12 pairs, not 72 independent videos. Invalid, missing or timed-out replies
block. Distinguish operational blocks and unrelated complaints from genuine
detections in the audit. Any missed defect or clean block is an error. Adding
review fails to improve the gate if it catches no extra defects or adds
false blocks without a gain. Inspect every wrong answer against its actual
export and label. Log any harness change after results here and rerun the
whole experiment if changed. Publish partial counts if stopped.

## Results

[The four arms](README.md#review-test) cover 72 trials. Adding the two
reviewers to code caught 24 more bad trials and blocked five clean ones.
The second reviewer added no catches or false blocks over the first.
Both saw the same seven frames of one template, and all 11 visual changes
were visible in the samples. This does not measure how often a reviewer
would catch a defect elsewhere in a video or on another channel.

The CLI reported $2.1879127 for 144 reviews and $0.0919211 for the agent
demo, or $2.2798338 total at list price. No call timed out or returned an
invalid review. No harness changes or reruns followed the results.

## Reproducing the comparison

Run `python3 -m scripts.review_test score` from the repository root. This reads
[the saved answers](review-answers.jsonl), validates the review JSON again and
checks the totals against [the results](review-results.json). It needs only
Python. The first line stores the model, six demo call prices, video hashes,
expected captions and both code verdicts (empty problem lists pass). IDs ending
in `a` are clean and `b` have the change above. Each remaining line contains
two replies in assigned order and their CLI prices for one video and round.

To rebuild the exports locally, run `python3 -m scripts.review_test build`.
The [generator](scripts/review_test.py) writes under `demo-output/review-test/`.
Fonts and encoder versions can change the hashes. For a new paid run, use a
separate working copy without the two saved review data files. Run the agent
demo there first for cost accounting, then build and run
`python3 -m scripts.review_test run`. The runner refuses to overwrite raw answers.
The CLI uses [safe mode and an empty tool list](https://code.claude.com/docs/en/cli-reference)
with [base64 image blocks](https://platform.claude.com/docs/en/build-with-claude/vision).

## Audit

I checked the decoded frame at each change against its clean counterpart,
matched the 24 hashes to the manifest and verified 180 frames in each file.
FFmpeg found a 1.30 s freeze at 2.60 s only in 10b. All files had audio except
02b. I kept the original labels.

- **Code misses.** The two checks passed 05b through 12b. They measure the
  opening, sound, padding and lettering. They do not compare spellings or
  totals with source data, check whether lettering covers a row, or test
  motion through the middle.
- **Audio misses.** Both slots passed 02b in every round. FFprobe showed
  only a video stream. The image inputs contain no evidence of missing sound.
- **Explanations.** Round 2, reviewer 2 correctly rejected 10b for the stale
  1986 board and caption at 3.5 s, but proposed two Italian wins by 1998.
  The clean frame and source show one (1982). Several rejections also mention
  the color of a banner alongside the actual defect.
- **Clean blocks.** Reviewer 1 blocked 06a in rounds 1 and 3, 04a in round
  2 and 10a in rounds 2 and 3. Reviewer 2 blocked only 10a in round 3.
  All six replies objected to gold behind a year's winner when another
  team led. I checked the frames against the winner table and the drawing
  code. The banner alternates mint and gold. The cumulative leader rows
  were correctly gold, and the brief did not reserve that color for them.
  The design can confuse a viewer, particularly with “Follow the gold”
  on 06a. These remain five false blocks on three clean files.
- **Reasons for blocking.** I read all 144 replies. Both reviewers named
  the actual defect on every blocked bad trial. No catch relied solely on
  a banner complaint or on a missing answer.
