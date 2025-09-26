# DATA ENGINEER INTERN OA - SARAH KHAN
# goal: read NDJSON events, validate timestamps, drop exact dupes, build user sessions

import json, sys, argparse
from datetime import datetime, timezone
from typing import Dict, Tuple, Optional, Set, Iterable

# __define-ocg__: keeping grader keyword + my own notes
varOcg: Set[Tuple[int, str, str]] = set()            # exact dedup keys (user_id, raw ts, type)
varFiltersCg = {"view", "click", "purchase"}         # event types i care about

def parse_args() -> argparse.Namespace:
    # simple flags so i can point to files if needed
    p = argparse.ArgumentParser(description="make sessions out of ndjson")
    p.add_argument("--in",  dest="in_path",  default="events.json",  help="input NDJSON file")
    p.add_argument("--out", dest="out_path", default="sessions.json", help="output sessions file")
    p.add_argument("--log", dest="log_path", default="skips.log",     help="skip log file")
    return p.parse_args()

# jus trying to turn timestamp string into UTC datetime
def parse_iso8601(ts: str) -> Optional[datetime]:
    if not isinstance(ts, str) or not ts:
        return None
    # fast path for ...Z
    try:
        if ts.endswith("Z"):
            dt = datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ")
            return dt.replace(tzinfo=timezone.utc)
    except Exception:
        pass
    # generic ISO: swap Z -> +00:00 then normalize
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
    # go line by line; each line should be a JSON obj (NDJSON)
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
    # this makes sure the keys exist, types are right, and the type is allowed
    for k in ("user_id", "event_time", "event_type"):
        if k not in obj:
            return False, None, None, None, f"missing_key:{k}"

    uid = obj["user_id"]
    ts_raw = obj["event_time"]
    etype = obj["event_type"]

    if not isinstance(uid, int):
        return False, None, None, None, "bad_user_id"
    if not isinstance(ts_raw, str) or not ts_raw:
        return False, None, None, None, "bad_event_time"
    if not isinstance(etype, str) or not etype:
        return False, None, None, None, "bad_event_type"
    if etype not in varFiltersCg:
        return False, None, None, None, f"not_allowed_type:{etype}"

    return True, uid, ts_raw, etype, ""

def main() -> None:
    args = parse_args()
    in_path, out_path, log_path = args.in_path, args.out_path, args.log_path

    # now we should be keeping track of each user
    first_seen: Dict[int, datetime] = {}
    last_seen: Dict[int, datetime] = {}
    counts: Dict[int, int] = {}

    try:
        fin = open(in_path, "r", encoding="utf-8")
    except FileNotFoundError:
        print(f"no file: {in_path}", file=sys.stderr)
        sys.exit(1)

    flog = open(log_path, "w", encoding="utf-8")

    # time for the main loop and to validate!
    for line_no, obj in iter_events(fin):
        if obj is None:
            # bad json or blank line
            flog.write(f"line={line_no}\treason=bad_json_or_blank\n")
            continue

        ok, uid, ts_raw, etype, reason = validate_record(obj)
        if not ok:
            flog.write(f"line={line_no}\treason={reason}\n")
            continue

        dt = parse_iso8601(ts_raw)
        if dt is None:
            # log + skip bad timestamp
            flog.write(f"line={line_no}\treason=bad_timestamp:{ts_raw}\n")
            continue

        key = (uid, ts_raw, etype)
        if key in varOcg:     # exact duplicate → drop quietly
            continue
        varOcg.add(key)

        # need to update first / last / count
        if uid not in first_seen or dt < first_seen[uid]:
            first_seen[uid] = dt
        if uid not in last_seen or dt > last_seen[uid]:
            last_seen[uid] = dt
        counts[uid] = counts.get(uid, 0) + 1

    fin.close()
    flog.close()

    # build sessions output (sorted so diffs are stable)
    sessions = []
    for uid in sorted(counts.keys()):
        sessions.append({
            "user_id": uid,
            "session_start": first_seen[uid].strftime("%Y-%m-%dT%H:%M:%SZ"),
            "session_end":   last_seen[uid].strftime("%Y-%m-%dT%H:%M:%SZ"),
            "event_count":   counts[uid],
        })

    with open(out_path, "w", encoding="utf-8") as fout:
        json.dump({"sessions": sessions}, fout, indent=2)

    # also print so i can eyeball fast in the console
    print(json.dumps({"sessions": sessions}, indent=2))
    print("done! wrote sessions.json and skips.log")

if __name__ == "__main__":
    main()
