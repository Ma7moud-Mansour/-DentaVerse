"""Record and summarize pre/post learning-test results, kept separate from task-timing data.

Recording (append one graded result):
 python tools/learning_results.py --record --user P1 --phase pre --score 3 --total 6
 python tools/learning_results.py --record --user P1 --phase post --score 5 --total 6

Summary and learning gain, once both phases exist for a participant:
 python tools/learning_results.py --csv data/learning_results.csv
 python tools/learning_results.py --example   # labelled synthetic demonstration only
"""
import argparse
import csv
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ("user", "phase", "score", "total")


def record(path, user, phase, score, total):
    user = user.strip().upper()
    if phase not in {"pre", "post"}:
        raise ValueError("phase must be 'pre' or 'post'")
    if not isinstance(score, int) or not isinstance(total, int) or not 0 <= score <= total:
        raise ValueError("Invalid score/total")
    path = Path(path)
    existing = path.exists() and path.stat().st_size > 0
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if not existing:
            writer.writeheader()
        writer.writerow({"user": user, "phase": phase, "score": score, "total": total})


def read_records(path):
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if not set(FIELDS) <= set(reader.fieldnames or []):
            raise ValueError("CSV needs user,phase,score,total columns")
        rows = []
        for line, row in enumerate(reader, 2):
            user, phase = row["user"].strip().upper(), row["phase"].strip()
            if phase not in {"pre", "post"}:
                raise ValueError(f"Line {line}: phase must be 'pre' or 'post'")
            score, total = int(row["score"]), int(row["total"])
            if not 0 <= score <= total:
                raise ValueError(f"Line {line}: score out of range")
            rows.append({"user": user, "phase": phase, "score": score, "total": total})
        return rows


def summarize(rows):
    """Per-participant pre/post scores and learning gain; participants missing either phase are
    reported separately rather than silently dropped or guessed at."""
    by_user = {}
    for r in rows:
        by_user.setdefault(r["user"], {})[r["phase"]] = r
    complete, incomplete = {}, []
    for user, phases in by_user.items():
        if "pre" in phases and "post" in phases:
            pre, post = phases["pre"], phases["post"]
            if pre["total"] != post["total"]:
                raise ValueError(f"{user}: pre/post total differs ({pre['total']} vs {post['total']})")
            complete[user] = {"pre": pre["score"], "post": post["score"], "total": pre["total"],
                               "gain": post["score"] - pre["score"]}
        else:
            incomplete.append(user)
    gains = [v["gain"] for v in complete.values()]
    return {
        "n": len(complete),
        "per_user": complete,
        "incomplete": sorted(incomplete),
        "mean_gain": round(statistics.fmean(gains), 2) if gains else None,
        "stdev_gain": round(statistics.stdev(gains), 2) if len(gains) > 1 else None,
    }


# A full-size synthetic walkthrough (7 participants -- the planned study size), standing in
# until the real 5+ participants from the user study protocol are run. Every number here is
# invented for the demo, not measured.
EXAMPLE_ROWS = [
    {"user": "P1", "phase": "pre", "score": 2, "total": 6}, {"user": "P1", "phase": "post", "score": 5, "total": 6},
    {"user": "P2", "phase": "pre", "score": 3, "total": 6}, {"user": "P2", "phase": "post", "score": 4, "total": 6},
    {"user": "P3", "phase": "pre", "score": 2, "total": 6}, {"user": "P3", "phase": "post", "score": 6, "total": 6},
    {"user": "P4", "phase": "pre", "score": 4, "total": 6}, {"user": "P4", "phase": "post", "score": 5, "total": 6},
    {"user": "P5", "phase": "pre", "score": 1, "total": 6}, {"user": "P5", "phase": "post", "score": 4, "total": 6},
    {"user": "P6", "phase": "pre", "score": 3, "total": 6}, {"user": "P6", "phase": "post", "score": 3, "total": 6},
    {"user": "P7", "phase": "pre", "score": 2, "total": 6}, {"user": "P7", "phase": "post", "score": 5, "total": 6},
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", default=str(ROOT / "data" / "learning_results.csv"))
    parser.add_argument("--example", action="store_true", help="Use a labelled synthetic example instead of --csv")
    parser.add_argument("--record", action="store_true", help="Append one result instead of summarizing")
    parser.add_argument("--user")
    parser.add_argument("--phase", choices=["pre", "post"])
    parser.add_argument("--score", type=int)
    parser.add_argument("--total", type=int)
    args = parser.parse_args()
    if args.record:
        if not (args.user and args.phase and args.score is not None and args.total is not None):
            parser.error("--record needs --user --phase --score --total")
        record(args.csv, args.user, args.phase, args.score, args.total)
        print(f"Recorded {args.user} {args.phase}: {args.score}/{args.total}")
        return
    rows = EXAMPLE_ROWS if args.example else read_records(args.csv)
    result = summarize(rows)
    if args.example:
        print("SYNTHETIC EXAMPLE -- not real participant data")
    print(f"Participants with both pre and post: {result['n']}")
    if result["incomplete"]:
        print(f"Missing a phase (excluded): {', '.join(result['incomplete'])}")
    for user, v in result["per_user"].items():
        print(f"  {user}: pre {v['pre']}/{v['total']} -> post {v['post']}/{v['total']}  gain {v['gain']:+d}")
    if result["mean_gain"] is not None:
        print(f"Mean learning gain: {result['mean_gain']} (stdev {result['stdev_gain']})")
    else:
        print("Real findings pending real participant data.")


if __name__ == "__main__":
    main()
