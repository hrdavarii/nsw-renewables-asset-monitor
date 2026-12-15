"""The analysis window, set in one place.

END_MONTH (environment variable, YYYY-MM) is the last full month analysed. The window is the 12 months
ending there; "recent" is its last 3 months, "last6" its last 6. Default: 2026-10 (Nov 2025 - Oct 2026).
Run `python3 scripts/period.py` to print the months as "YYYY:MM" pairs (used by download.sh).
"""
import os
import pandas as pd

END_MONTH = os.environ.get("END_MONTH", "2026-10")
_end = pd.Period(END_MONTH, "M")
MONTHS = [str(_end - i) for i in range(11, -1, -1)]          # e.g. ["2025-11", ..., "2026-10"]
RECENT = MONTHS[-3:]
LAST6 = MONTHS[-6:]
LAST = MONTHS[-1]
START_DATE = MONTHS[0] + "-01"                                # first day of the window
END_DATE = str(_end.end_time.date())                          # last day of the window
RECENT_START = RECENT[0] + "-01"
YYYYMM = LAST.replace("-", "")                                # suffix of the registration files
NEXT_MONTH_START = str((_end + 1).start_time.date())


def label(months):
    """'Aug-Oct 2026' or 'Nov 2025 - Oct 2026'."""
    a, b = pd.Period(months[0], "M"), pd.Period(months[-1], "M")
    if a.year == b.year:
        return f"{a.strftime('%b')}-{b.strftime('%b %Y')}"
    return f"{a.strftime('%b %Y')} - {b.strftime('%b %Y')}"


WINDOW_LABEL = label(MONTHS)
RECENT_LABEL = label(RECENT)

if __name__ == "__main__":
    print(" ".join(m.replace("-", ":") for m in MONTHS))
