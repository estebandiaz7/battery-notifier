#!/usr/bin/env python3
"""macOS battery notifier: one-shot or foreground watch, no LaunchAgent."""

from __future__ import annotations

import argparse
from datetime import datetime
import re
import subprocess
import sys
import time


def run_pmset() -> str:
    result = subprocess.run(
        ["pmset", "-g", "batt"],
        capture_output=True,
        text=True,
        timeout=10,
    )
    if result.returncode != 0:
        err = (result.stderr or result.stdout or "").strip() or f"exit {result.returncode}"
        raise RuntimeError(f"pmset failed: {err}")
    return result.stdout or ""


def parse_battery(text: str) -> tuple[int | None, bool, bool]:
    """
    Returns (percent_0_100_or_none, drawing_from_ac, is_discharging).
    """
    lines = text.splitlines()
    first = lines[0] if lines else ""
    drawing_from_ac = "AC Power" in first

    percent: int | None = None
    m = re.search(r"InternalBattery-\d+[^\n]*?(\d+)%", text, re.IGNORECASE)
    if m:
        percent = int(m.group(1))
    else:
        m2 = re.search(r"(\d+)%", text)
        if m2:
            percent = int(m2.group(1))

    discharging = "discharging" in text.lower()
    return percent, drawing_from_ac, discharging


def applescript_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def notify_notification(title: str, message: str, *, sound_name: str | None) -> bool:
    base = (
        f'display notification "{applescript_escape(message)}" '
        f'with title "{applescript_escape(title)}"'
    )
    script = (
        f'{base} sound name "{applescript_escape(sound_name)}"'
        if sound_name is not None
        else base
    )
    result = subprocess.run(
        ["osascript", "-e", script],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        err = (result.stderr or result.stdout or "").strip() or f"exit {result.returncode}"
        print(f"warning: osascript notification failed ({err})", file=sys.stderr)
        return False
    return True


def notify_dialog(title: str, message: str) -> bool:
    """Modal alert; use when Notification Center shows nothing (still no terminal output on success)."""
    script = (
        f'display alert "{applescript_escape(title)}" '
        f'message "{applescript_escape(message)}" as warning'
    )
    result = subprocess.run(
        ["osascript", "-e", script],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        err = (result.stderr or result.stdout or "").strip() or f"exit {result.returncode}"
        print(f"warning: osascript dialog failed ({err})", file=sys.stderr)
        return False
    return True


def notify(
    title: str,
    message: str,
    *,
    use_dialog: bool,
    sound_name: str | None,
) -> bool:
    return (
        notify_dialog(title, message)
        if use_dialog
        else notify_notification(title, message, sound_name=sound_name)
    )


def should_alert(
    percent: int | None,
    _drawing_from_ac: bool,
    discharging: bool,
    threshold: int,
    only_discharging: bool,
) -> tuple[bool, str]:
    if percent is None:
        return False, "no battery percentage found (desktop or unexpected pmset output)"
    if only_discharging and not discharging:
        return False, f"at {percent}% but not discharging (skipped)"
    if percent > threshold:
        return False, f"battery at {percent}% (above {threshold}%)"
    return True, f"battery at {percent}%"


def power_state_label(discharging: bool) -> str:
    return "discharging" if discharging else "charging"


def check_time_hhmm() -> str:
    return datetime.now().strftime("%H:%M")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Notify when macOS battery is low or sufficiently charged (manual run)."
        ),
    )
    parser.add_argument(
        "--threshold",
        type=int,
        default=21,
        metavar="N",
        help="notify when charge is at or below this percent (default: 21)",
    )
    parser.add_argument(
        "--full-threshold",
        type=int,
        default=85,
        metavar="N",
        help="notify when charging reaches or exceeds this percent (default: 85)",
    )
    parser.add_argument(
        "--watch",
        action="store_true",
        help="keep running and notify once each time level drops to or below threshold until it rises above again",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=60,
        metavar="SEC",
        help="seconds between checks in watch mode (default: 60)",
    )
    parser.add_argument(
        "--only-discharging",
        action="store_true",
        help="only notify when the battery is discharging (not while on AC/charging)",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="suppress non-error stdout",
    )
    parser.add_argument(
        "--dialog",
        action="store_true",
        help="show a modal alert instead of a notification (use if banners never appear)",
    )
    parser.add_argument(
        "--sound",
        action="store_true",
        help='with notifications only: include system sound "Glass" (helps if banner is suppressed but delivery still happens)',
    )
    args = parser.parse_args()
    if args.threshold < 0 or args.threshold > 100:
        print("error: --threshold must be between 0 and 100", file=sys.stderr)
        return 2
    if args.full_threshold < 0 or args.full_threshold > 100:
        print("error: --full-threshold must be between 0 and 100", file=sys.stderr)
        return 2
    if args.interval < 1:
        print("error: --interval must be at least 1", file=sys.stderr)
        return 2

    low_notified = False
    full_notified = False

    def one_pass() -> int:
        nonlocal low_notified, full_notified
        try:
            text = run_pmset()
        except (RuntimeError, subprocess.TimeoutExpired, OSError) as e:
            print(f"error: {e}", file=sys.stderr)
            return 1

        percent, drawing_from_ac, discharging = parse_battery(text)
        alert, detail = should_alert(
            percent,
            drawing_from_ac,
            discharging,
            args.threshold,
            args.only_discharging,
        )
        state_label = power_state_label(discharging)
        high_alert = percent is not None and not discharging and percent >= args.full_threshold
        high_detail = f"battery at {percent}% (at or above {args.full_threshold}%)"
        sound_name = "Glass" if args.sound and not args.dialog else None

        if percent is None:
            print(f"error: {detail}", file=sys.stderr)
            return 1

        if not alert:
            low_notified = False
        if not high_alert:
            full_notified = False

        if not alert and not high_alert:
            if not args.quiet:
                print(f"{check_time_hhmm()} {detail} ({state_label})")
            return 0

        if args.watch and alert:
            if low_notified:
                if not args.quiet:
                    print(
                        f"{check_time_hhmm()} still low: {detail} "
                        f"(already notified until above threshold) ({state_label})"
                    )
            else:
                notify(
                    "Battery low",
                    f"{percent}% — at or below {args.threshold}%",
                    use_dialog=args.dialog,
                    sound_name=sound_name,
                )
                low_notified = True
                if not args.quiet:
                    print(f"{check_time_hhmm()} notified: {detail} ({state_label})")
        elif not args.watch and alert:
            notify(
                "Battery low",
                f"{percent}% — at or below {args.threshold}%",
                use_dialog=args.dialog,
                sound_name=sound_name,
            )
            if not args.quiet:
                print(f"{check_time_hhmm()} notified: {detail} ({state_label})")

        if args.watch and high_alert:
            if full_notified:
                if not args.quiet:
                    print(
                        f"{check_time_hhmm()} still high: {high_detail} "
                        f"(already notified until below threshold) ({state_label})"
                    )
            else:
                notify(
                    "Battery charged",
                    f"{percent}% — at or above {args.full_threshold}%",
                    use_dialog=args.dialog,
                    sound_name=sound_name,
                )
                full_notified = True
                if not args.quiet:
                    print(f"{check_time_hhmm()} notified: {high_detail} ({state_label})")
        elif not args.watch and high_alert:
            notify(
                "Battery charged",
                f"{percent}% — at or above {args.full_threshold}%",
                use_dialog=args.dialog,
                sound_name=sound_name,
            )
            if not args.quiet:
                print(f"{check_time_hhmm()} notified: {high_detail} ({state_label})")
        return 0

    if not args.watch:
        return one_pass()

    while True:
        one_pass()
        time.sleep(args.interval)


if __name__ == "__main__":
    raise SystemExit(main())