<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo.svg">
    <img src="assets/logo-light.svg" alt="Channel Engine" width="120" height="120">
  </picture>
</p>

# Channel Engine

I run eight YouTube channels with an automated daily workflow. This is that workflow, cut down to nine small files you can run on your own computer in one command.

It finds where viewers stop watching, measures the last video's frames and sound, decides what to make next, draws and captions the video, has it reviewed twice, and posts it only if every check passes. The real one is described [on my site](https://mjeneidi.com/agents#channel-system).

![Three frames from the video the demo makes](assets/demo.png)

The rules and thresholds come from the real system. Accounts, private data and live uploading are left out, so the demo posts to a local folder.

## Run a day

Use Python 3.11+ on macOS or Linux with FFmpeg and ffprobe on PATH.
FFmpeg needs libass, libx264 and AAC. Use a system font such as Arial or Liberation Sans.
There are no Python packages to install. No account, network or API key is needed.

```sh
python3 -m channel_engine demo
python3 -m unittest discover -s tests -v
```

[The demo](channel_engine/__main__.py) uses two synthetic channels and a fixed clock.
Amber repeats a format and posts to `demo-output/amber/published/`.
Blue changes the opening words. A late receipt reveals a post earlier that day.
Blue keeps its reviewed video in `demo-output/blue/final.mp4` and holds it.
Each folder contains the two verdicts and the decision. Only Amber gets a receipt.

```mermaid
flowchart LR
  S[Lock or resume] --> R[Compare retention] --> F[Inspect prior video]
  F --> D[Explore or repeat] --> M[Draw race] --> E[Edit]
  E --> V{Two passes on same bytes?}
  V -->|No| B[Block]
  V -->|Yes| G{Gate still open?}
  G -->|No| H[Hold]
  G -->|Yes| P[Copy to local folder]
  P --> C{Hash matches?}
  C -->|No| B
  C -->|Yes| L[Log verified post]
  H --> A[Record outcome]
  L --> A
```

## Follow the code

| Workflow | What it does | What blocks it |
|---|---|---|
| 1. [Schedule](channel_engine/schedule.py) | Lock the run and checkpoint channels. The [template](daily.plist) runs at 10 a.m. local time. | A busy lock, usage limit, failure or four-hour cap stops the pass. |
| 2. [Retention](channel_engine/retention.py) | Compare the top and bottom view quarters within one channel. | Missing windows or fewer than three videos per side prevent a diagnosis. |
| 3. [Frames](channel_engine/frames.py) | Sample motion, cuts, brightness, first sound, mono level and black borders. | A decode error stops measurement. Missing audio fails review. |
| 4. [Decide](channel_engine/decide.py) | Score formats against the channel's last 20 day-one observations. | Below 10,000 mean views on the latest two mature uploads, explore. Otherwise repeat. |
| 5. [Maker](channel_engine/maker.py) | Draw cumulative wins for 18 [men's World Cup finals](https://www.rsssf.org/tablesw/worldcup.html) from 1954 to 2022. | A missing event or failed encode stops the build. |
| 6. [Edit](channel_engine/edit.py) | Burn timed words as ASS subtitles and normalize audio in two passes. | Overlap, over 10 words/s, cues over 1.2 s or loudness range over 13 LU after retry. |
| 7. [Review](channel_engine/review.py) | Check the export and its lettering independently. Bind both verdicts to SHA-256. | Frozen start, blank frame, quiet audio, black bars, low or faint text, a failure or changed bytes. |
| 8. [Gate and post](channel_engine/post.py) | Recheck timing, copy locally, read back and verify before logging. | A manual hold, daily cap or spacing rule stops posting. A failed readback prevents a receipt. |
| 9. [Learn](channel_engine/learn.py) | Record the outcome and compare historical median views with and without the format. | A lesson stays a hypothesis until each side has three measured videos. |

The first reading at 24 to 48 hours scores a format. An upload must be 72 hours old at collection to set the baseline.
A single 2x result earns another test. Two or more tests with a median of at least 1.5x earn more variations.
The last ten moves determine which exploration choice is furthest below target.
The repeat threshold uses the latest mature view counts, a separate decision from the day-one score.

The demo uses one post per New York day with four hours between posts.
The alternative trajectory gate protects a rising Short. It checks 12-hour view rates against a channel floor and 15% of peak, capped at 100 views/hour.
Ten views can release a young upload. A 48-hour ceiling prevents an indefinite hold.

## What the real data shows

[Aggregate results](results.json) cover **844 mature videos across 44 channels** with a recorded three-second watch ratio.
The other 25 mature videos lacked that reading. No missing value was filled in.

| Position | Median watch ratio | Videos |
|---|---:|---:|
| 3 seconds | 113.494% | 844 |
| Midpoint | 53.145% | 844 |
| End, mean of the final five buckets | 30.209% | 844 |

[YouTube counts repeated watches](https://developers.google.com/youtube/analytics/metrics#audienceWatchRatio).
The ratio can exceed 100%. It cannot tell us the share of unique viewers still present.

**Where does watching fall most?** Compare adjacent channel medians from the first measured second through 3 seconds, 10 seconds, midpoint and end.
Use complete curves longer than 20 seconds so the windows stay in order.
Of 42 eligible channels, 37 lost most from 3 to 10 seconds (EARLY) and five after midpoint (PAYOFF).

**Where do winners pull ahead?** Exclude videos below 15% of their channel median views from the quarter split.
Find the biggest increase of at least three percentage points that ends in a positive lead.
Of 31 channels with a clear stage, 23 widened their lead most at EARLY, three at HOOK, three at MID and two at PAYOFF.
This compares groups. It answers a different question from absolute loss.

**Does early retention track views?** Pooled Spearman rho was **0.0804** across 844 pairs.
The 95% bootstrap interval was **[-0.0139, 0.1797]**. The association was weak and its direction is uncertain.
[The measurement script](scripts/measure.py) samples 44 whole channels with replacement 2,000 times, reranks videos with average ties and takes the 2.5th and 97.5th percentiles.
Larger channels contribute more videos. Topics, exposure and upload ages vary. These observations cannot establish that an edit caused more views.

## Scope and limits

- The public input is a list of tournament winners. Germany includes West Germany. Ties keep the earlier leader first.
  Python and ASS replace the production Remotion renderer. The six-second race compresses timing and omits the rewind, flags and long reveal.
  A bundled scoreboard effect supplies sound. The timed words are synthetic annotations.
- The runner uses a POSIX lock and an alarm. A usage limit leaves a partial status. Rerunning within 20 hours skips completed channels.
  It checkpoints whole channels and omits the production queue and provider retries. The template is inert until configured and installed.
- Both channels start with work due. The demo skips inventory selection and injects a late log entry before the final gate.
  Two deterministic checks replace independent editorial reviews. They cannot judge storytelling. Local verification proves byte equality, not public playback.
- The [measurement script](scripts/measure.py) accepts one JSON path per channel. Each file has a `mature` array with `age_h`, `duration` in seconds, `views`, `r1s`, `r3s`, `r10s`, `r50`, `r_end` and optional `engaged_rate`.
  Running it replaces `results.json`. The demo never calls it. Raw rows, channel identities, collectors and live publishing stay private to protect accounts and audiences.
