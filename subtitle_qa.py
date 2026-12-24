#!/usr/bin/env python3
"""
Subtitle QA Checker — automated first-pass checks for .srt subtitle files.

For years I checked these rules by eye: is a subtitle on screen long enough
to read, is the line too long, does it collide with the next one? This tool
does that first pass in seconds, so human judgement can go where it matters —
translation quality, tone, and meaning.

Standard library only. No installs needed.

Usage:
    python subtitle_qa.py samples/sample-flawed.srt
    python subtitle_qa.py samples/sample-flawed.srt --csv report.csv
    python subtitle_qa.py samples/sample-flawed.srt --json report.json
    python subtitle_qa.py samples/sample-flawed.srt --max-cps 17 --max-line 37

Exit code 0 = no errors, 1 = errors found (warnings alone still pass),
2 = the file could not be read or parsed.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Default rules, based on common streaming delivery practice.
# Every threshold is adjustable from the command line, because each
# platform and language has its own style guide.
DEFAULTS = {
    "max_cps": 20.0,        # characters per second (reading speed)
    "max_line_chars": 42,   # characters per line
    "max_lines": 2,         # lines per subtitle
    "min_duration": 0.833,  # seconds (20 frames at 24fps)
    "max_duration": 7.0,    # seconds
    "min_gap": 0.083,       # seconds between subtitles (2 frames at 24fps)
}

TIMING_RE = re.compile(
    r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*"
    r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})"
)
TAG_RE = re.compile(r"<[^>]+>|\{[^}]*\}")


@dataclass
class Cue:
    index: int
    start: float          # seconds
    end: float            # seconds
    lines: list[str]

    @property
    def duration(self) -> float:
        return self.end - self.start

    @property
    def text(self) -> str:
        return " ".join(self.lines)

    @property
    def char_count(self) -> int:
        # Formatting tags are not read by the viewer, so they don't count.
        return len(TAG_RE.sub("", self.text))

    @property
    def cps(self) -> float:
        return self.char_count / self.duration if self.duration > 0 else float("inf")


@dataclass
class Issue:
    cue: int
    severity: str   # "error" or "warning"
    rule: str
    detail: str


@dataclass
class Report:
    file: str
    cue_count: int
    issues: list[Issue] = field(default_factory=list)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "warning"]


def _to_seconds(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def parse_srt(text: str) -> list[Cue]:
    """Parse SRT content into cues. Raises ValueError on a malformed block."""
    # Normalise line endings and drop a UTF-8 BOM if present.
    text = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    cues: list[Cue] = []
    for block in re.split(r"\n\s*\n", text.strip()):
        if not block.strip():
            continue
        lines = block.strip().split("\n")
        # First line is usually the cue number; tolerate its absence.
        if lines and lines[0].strip().isdigit():
            index = int(lines[0].strip())
            lines = lines[1:]
        else:
            index = len(cues) + 1
        if not lines:
            raise ValueError(f"Cue {index}: missing timing line")
        match = TIMING_RE.search(lines[0])
        if not match:
            raise ValueError(f"Cue {index}: cannot read timing '{lines[0]}'")
        start = _to_seconds(*match.groups()[:4])
        end = _to_seconds(*match.groups()[4:])
        cues.append(Cue(index=index, start=start, end=end, lines=lines[1:]))
    return cues


def check_cues(cues: list[Cue], rules: dict) -> list[Issue]:
    issues: list[Issue] = []
    for pos, cue in enumerate(cues):
        def add(severity: str, rule: str, detail: str) -> None:
            issues.append(Issue(cue.index, severity, rule, detail))

        if not cue.text.strip():
            add("error", "empty-text", "Subtitle has no text")
        if cue.duration <= 0:
            add("error", "timing", f"End time is not after start time ({cue.duration:.3f}s)")
            continue  # duration-based checks would be meaningless
        if cue.duration < rules["min_duration"]:
            add("warning", "min-duration",
                f"On screen for {cue.duration:.2f}s, below the {rules['min_duration']:.2f}s minimum")
        if cue.duration > rules["max_duration"]:
            add("warning", "max-duration",
                f"On screen for {cue.duration:.2f}s, above the {rules['max_duration']:.0f}s maximum")
        if cue.cps > rules["max_cps"]:
            add("error", "reading-speed",
                f"{cue.cps:.1f} chars/sec exceeds the {rules['max_cps']:.0f} limit — too fast to read")
        if len(cue.lines) > rules["max_lines"]:
            add("error", "line-count",
                f"{len(cue.lines)} lines, more than the {rules['max_lines']} allowed")
        for line in cue.lines:
            visible = len(TAG_RE.sub("", line))
            if visible > rules["max_line_chars"]:
                add("error", "line-length",
                    f"Line of {visible} characters exceeds the {rules['max_line_chars']} limit: '{line.strip()}'")
        if pos + 1 < len(cues):
            gap = cues[pos + 1].start - cue.end
            if gap < 0:
                add("error", "overlap",
                    f"Overlaps the next subtitle by {abs(gap):.3f}s")
            elif gap < rules["min_gap"]:
                add("warning", "min-gap",
                    f"Only {gap:.3f}s before the next subtitle, below the {rules['min_gap']:.3f}s minimum")
    return issues


def check_file(path: Path, rules: dict) -> Report:
    cues = parse_srt(path.read_text(encoding="utf-8-sig"))
    return Report(file=str(path), cue_count=len(cues), issues=check_cues(cues, rules))


def print_report(report: Report) -> None:
    print(f"\n{report.file}: {report.cue_count} subtitles checked")
    if not report.issues:
        print("  ✓ No issues. This file passes every rule.")
        return
    for issue in report.issues:
        mark = "✗" if issue.severity == "error" else "!"
        print(f"  {mark} Cue {issue.cue} [{issue.rule}] {issue.detail}")
    print(f"\n  {len(report.errors)} error(s), {len(report.warnings)} warning(s)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Automated first-pass QA for .srt subtitle files.")
    parser.add_argument("files", nargs="+", help="One or more .srt files to check")
    parser.add_argument("--max-cps", type=float, default=DEFAULTS["max_cps"],
                        help="Maximum reading speed, characters per second (default 20)")
    parser.add_argument("--max-line", type=int, default=DEFAULTS["max_line_chars"],
                        help="Maximum characters per line (default 42)")
    parser.add_argument("--max-lines", type=int, default=DEFAULTS["max_lines"],
                        help="Maximum lines per subtitle (default 2)")
    parser.add_argument("--min-duration", type=float, default=DEFAULTS["min_duration"],
                        help="Minimum seconds on screen (default 0.833)")
    parser.add_argument("--max-duration", type=float, default=DEFAULTS["max_duration"],
                        help="Maximum seconds on screen (default 7)")
    parser.add_argument("--min-gap", type=float, default=DEFAULTS["min_gap"],
                        help="Minimum seconds between subtitles (default 0.083)")
    parser.add_argument("--csv", metavar="PATH", help="Also write all issues to this CSV file")
    parser.add_argument("--json", metavar="PATH", help="Also write all issues to this JSON file")
    args = parser.parse_args(argv)

    rules = {
        "max_cps": args.max_cps,
        "max_line_chars": args.max_line,
        "max_lines": args.max_lines,
        "min_duration": args.min_duration,
        "max_duration": args.max_duration,
        "min_gap": args.min_gap,
    }

    reports: list[Report] = []
    for name in args.files:
        try:
            reports.append(check_file(Path(name), rules))
        except (OSError, ValueError) as exc:
            print(f"Could not check {name}: {exc}", file=sys.stderr)
            return 2

    for report in reports:
        print_report(report)

    all_issues = [
        {"file": r.file, "cue": i.cue, "severity": i.severity, "rule": i.rule, "detail": i.detail}
        for r in reports for i in r.issues
    ]
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=["file", "cue", "severity", "rule", "detail"])
            writer.writeheader()
            writer.writerows(all_issues)
        print(f"\nCSV report written to {args.csv}")
    if args.json:
        Path(args.json).write_text(json.dumps(all_issues, indent=2), encoding="utf-8")
        print(f"JSON report written to {args.json}")

    return 1 if any(r.errors for r in reports) else 0


if __name__ == "__main__":
    sys.exit(main())
