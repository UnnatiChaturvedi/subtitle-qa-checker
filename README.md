# Subtitle QA Checker

I spent years checking subtitle files by eye — timing, reading speed, line
length, the gap before the next line appears. It is careful, repetitive work,
and exactly the kind a small tool should do first, so human judgement can go
where it actually matters: translation quality, tone, and meaning.

So I built one. This is a Python command-line tool that runs an automated
first-pass QA on `.srt` subtitle files and reports every rule a file breaks,
cue by cue.

## What it checks

| Rule | Default | Why it matters |
| --- | --- | --- |
| Reading speed | ≤ 20 characters/second | Faster than this, viewers cannot finish the line |
| Line length | ≤ 42 characters/line | Longer lines overflow the safe area of the screen |
| Lines per subtitle | ≤ 2 | More than two lines covers the picture |
| Minimum duration | ≥ 0.83s | A subtitle that blinks past might as well not exist |
| Maximum duration | ≤ 7s | A subtitle that lingers distracts from the next scene |
| Gap between subtitles | ≥ 0.083s | The eye needs a beat to register a change |
| Overlaps | none | Two subtitles cannot share the screen |
| Empty text | none | A timing block with no words is always a mistake |

Defaults follow common streaming delivery practice. Every threshold is a
command-line option, because each platform and language has its own style
guide — a children's programme and a fast-paced drama do not read at the
same speed.

## Run it

No installs needed — Python 3.10+ standard library only.

```bash
# Check a file
python subtitle_qa.py samples/sample-flawed.srt

# Check several files, and save the report for a vendor or a tracker
python subtitle_qa.py episode1.srt episode2.srt --csv report.csv --json report.json

# Apply a stricter style guide
python subtitle_qa.py episode1.srt --max-cps 17 --max-line 37
```

Sample output, from the deliberately flawed sample in this repository:

```
samples/sample-flawed.srt: 7 subtitles checked
  ✗ Cue 1 [reading-speed] 74.0 chars/sec exceeds the 20 limit — too fast to read
  ✗ Cue 1 [line-length] Line of 74 characters exceeds the 42 limit
  ✗ Cue 3 [line-count] 3 lines, more than the 2 allowed
  ✗ Cue 4 [overlap] Overlaps the next subtitle by 0.200s
  ! Cue 6 [min-duration] On screen for 0.50s, below the 0.83s minimum

  6 error(s), 2 warning(s)
```

Errors fail the file (exit code 1), warnings do not — the same distinction a
delivery team makes between "send it back" and "fix it if you can." That makes
the tool safe to drop into a delivery pipeline or a pre-submission checklist.

## Design choices

- **Formatting tags don't count.** `<i>italics</i>` markers are invisible to
  the viewer, so they are stripped before measuring reading speed and line
  length.
- **Rules are data, not hard-coded.** Thresholds live in one dictionary and
  map one-to-one to command-line flags, so a new style guide is a new set of
  numbers, not a code change.
- **Reports are built for hand-off.** Console output for a quick check, CSV
  for trackers and vendor feedback, JSON for anything downstream.
- **Tested.** Seven unit tests cover every rule, the clean-file case, tag
  handling, and malformed input:

```bash
python -m unittest discover tests
```

## What's next

- WebVTT (`.vtt`) support alongside SRT
- A per-language profile file, so a whole delivery batch shares one style guide
- A summary view across a season: error rate per episode, per vendor, per rule —
  the pattern is usually more useful than any single flag

---

*One pearl on the thread: localization operations, automated with the same
care I once applied by hand.*
