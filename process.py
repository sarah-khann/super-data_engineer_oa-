#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Data Engineer Intern challenge
# - read events.json line by line
# - validate timestamps (skip bad ones, log why/where)
# - drop exact duplicates
# - build per-user session summary (first, last, count)
# - output sessions.json + log skipped stuff

import argparse
import json
import sys
from datetime import datetime, timezone
from typing import Dict, Tuple, Set, Optional, Iterable

# __define-ocg__: config + state vars
varOcg: Set[Tuple[int, str, str]] = set()          # keep track of dedup keys
varFiltersCg = {"view", "click", "purchase"}       # only allow these event types

def parse_args() -> argparse.Namespace:
    # handle cli args
    p = argparse.ArgumentParser(description="Build per-user sessions from NDJSON.")
    p.add_argument("--in",  dest="in_path",  default="events.json",  help="input NDJSON file")
    p.add_argument("--out", dest="out_path", default="sessions.json", help="output sessions file")
    p.add_argument("--log", dest="log_path", default="skips.log",     help="skip log file")
    return p.parse_args()

def parse_iso8601(ts: str) -> Optional[datetime]:
    # try parsing timestamp → return UTC datetime or None if bad
    if not isinstance(ts, str) or not ts:
        return None
    try:
        if ts.endswith("Z"):
            dt = datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ")
            return dt.replace(tzinfo=timezone.utc)
    except Exception:
        pass
    try:
        canon = ts.replace("Z", "+00:00")
        dt = datetime.fromisoformat(canon)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        else:
            dt = dt.astimezone(timezone.utc)
        return dt
    except Exception:
        return None

def iter_events(fp) -> Iterable[Tuple[int, Optional[dict]]]:
    # yield (line number, json obj or None if bad)
    for idx, raw in enumerate(fp, start=1):
        row = raw.strip()
        if not row:
            yield idx, None
            continue
        try:
            yield idx, json.loads(row)
        except json.JSONDecodeError:
            yield idx, None

def validate_record(obj: dict):
    # quick check: required keys + types + allowed event_type
    for k in ("user_id", "event_time", "event_type"):
        if k not in obj:
            return False, None, None, None, f"missing_key:{k}"

    uid = obj["user_id"]
    ts_raw = obj["event_time"]
    etype = obj["event_type"]

    if not isinstance(uid, int):
        return False, None, None, None, "invalid_user_id_type"
    if not isinstance(ts_raw, str) or not ts_raw:
        return False, None, None, None, "invalid_event_time_type"
    if not isinstance(etype, str) or not etype:
        return False, None, None, None, "invalid_event_type_type"

    if etype not in varFiltersCg:
        return False, None, None, None, f"unexpected_event_type:{etype}"

    return True, uid, ts_raw, etype, ""

def main() -> None:
    args = parse_args()
    in_path, out_path, log_path = args.in_path, args.out_path, args.log_path

    # per-user state
    first_seen: Dict[int, datetime] = {}
    last_seen: Dict[int, datetime] = {}
    counts: Dict[int, int] = {}

    # counters just for sanity
    total_lines = kept = skipped_json = skipped_schema = skipped_time = skipped_type = deduped = 0

    try:
        fin = open(in_path, "r", encoding="utf-8")
    except FileNotFoundError:
        print(f"file not found: {in_path}", file=sys.stderr)
        sys.exit(1)

    flog = open(log_path, "w", encoding="utf-8")

    for line_no, obj in iter_events(fin):
        total_lines += 1
        if obj is None:
            flog.write(f"line={line_no}\treason=bad_json_or_blank\n")
            skipped_json += 1
            continue

        ok, uid, ts_raw, etype, reason = validate_record(obj)
        if not ok:
            if reason.startswith("unexpected_event_type"):
                skipped_type += 1
            else:
                skipped_schema += 1
            flog.write(f"line={line_no}\treason={reason}\n")
            continue

        dt = parse_iso8601(ts_raw)
        if dt is None:
            flog.write(f"line={line_no}\treason=bad_timestamp:{ts_raw}\n")
            skipped_time += 1
            continue

        key = (uid, ts_raw, etype)
        if key in varOcg:
            deduped += 1
            continue
        varOcg.add(key)

        # update session stats
        if uid not in first_seen or dt < first_seen[uid]:
            first_seen[uid] = dt
        if uid not in last_seen or dt > last_seen[uid]:
            last_seen[uid] = dt
        counts[uid] = counts.get(uid, 0) + 1
        kept += 1

    fin.close()
    flog.close()

    # build sessions output
    sessions = []
    for uid in sorted(counts.keys()):
        sessions.append({
            "user_id": uid,
            "session_start": first_seen[uid].strftime("%Y-%m-%dT%H:%M:%SZ"),
            "session_end": last_seen[uid].strftime("%Y-%m-%dT%H:%M:%SZ"),
            "event_count": counts[uid],
        })

    with open(out_path, "w", encoding="utf-8") as fout:
        json.dump({
            "sessions": sessions,
            "run_stats": {
                "total_lines": total_lines,
                "kept": kept,
                "deduped": deduped,
                "skipped": {
                    "bad_json_or_blank": skipped_json,
                    "schema_or_type": skipped_schema,
                    "unexpected_event_type": skipped_type,
                    "bad_timestamp": skipped_time,
                },
            },
        }, fout, indent=2)

    # print to stdout too (easy check)
    print(json.dumps({"sessions": sessions}, indent=2))

if __name__ == "__main__":
    main()

# Data Quality – quick checks
# - Enforce schema: user_id:int, event_time:str, event_type:str (log missing key).
# - Timestamp: ISO-8601 only; normalize to UTC; log bad strings with line numbers.
# - Event vocab: whitelist {view, click, purchase}; skip + log anything else.
# - Dedup: exact match on (user_id, raw event_time string, event_type).
# - Observability: write skips.log (reasons + lines) and include run_stats in sessions.json.
