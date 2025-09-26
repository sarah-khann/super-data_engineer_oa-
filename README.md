# Data Engineer Intern OA – Sarah Khan

## what this does
- reads `events.json` (NDJSON: one JSON per line)
- checks timestamps (skips + logs bad ones)
- drops exact duplicates
- builds per-user sessions with:
  - first event (session_start)
  - last event (session_end)
  - total count

## how to run !!!!
```bash
python3 process.py --in events.json --out sessions.json --log skips.log
