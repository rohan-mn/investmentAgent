# Dashboard patch

- Reads the backend `chartable` and `availability_note` fields.
- Skips non-chartable instruments in the all-funds request runner.
- Displays an unspecified SGB as `Not charted` instead of `Failed`.
- Keeps backwards compatibility with an older backend by treating a missing `chartable` field as `true`.
