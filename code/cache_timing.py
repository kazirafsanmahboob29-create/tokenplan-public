# ruff: noqa: E501
"""How long does FreeInference keep a cache? A randomized test: same model, same text, different pauses. Free, no spend.

Rules: docs/cache_timing_plan.md. Each conversation is new random text. Its second request comes after a pause chosen at random. Only counts are saved.

    TOKENPLAN_ALLOW_LIVE=1 python code/cache_timing.py run
    python code/cache_timing.py report
"""

import heapq
import json
import random
import secrets
import statistics
import sys
import time
import urllib.error
from pathlib import Path

import cache_experiment as base

LOG = Path("data/live/cache_timing.jsonl")
PAUSES = (1, 3, 6, 10, 15, 30, 60, 120)  # minutes
REPEATS, MINUTE, SPACING, SEED, MAX_ERRORS = 5, 60, 20, 20270101, 5


def plan():
    out = [(model, pause) for model in base.MODELS for pause in PAUSES for _ in range(REPEATS)]
    random.Random(SEED).shuffle(out)
    return out


def saved():
    return (
        [json.loads(line) for line in LOG.read_text(encoding="utf-8").splitlines()]
        if LOG.exists()
        else []
    )


def ask(model, messages):
    """One request: its counts, the reply, and when it began and ended."""
    began = time.time()
    reply = base.call(
        "/chat/completions",
        {"model": model, "messages": messages, "max_tokens": 64, "temperature": 0},
    )
    said = ((reply.get("choices") or [{}])[0].get("message") or {}).get("content") or "OK"
    return base.counts(reply), said, began, time.time()


def run():
    LOG.parent.mkdir(parents=True, exist_ok=True)
    done, todo, waiting, errors = {r["id"] for r in saved()}, [], [], 0
    todo = [(i, *c) for i, c in enumerate(plan()) if i not in done][::-1]
    print(
        f"{len(todo)} conversations to run; about {(len(todo) * SPACING / MINUTE + max(PAUSES)) / 60:.1f} hours at most",
        flush=True,
    )
    next_start = time.time()
    while todo or waiting:
        now = time.time()
        due = waiting and waiting[0][0] <= now
        if not due and not (todo and next_start <= now):
            time.sleep(
                max(0.05, min([w[0] for w in waiting[:1]] + [next_start] * bool(todo)) - now)
            )
            continue
        i = waiting[0][1] if due else todo[-1][0]
        try:
            if due:
                _, i, model, pause, messages, first, ended = heapq.heappop(waiting)
                second, _, began, _ = ask(model, messages)
                row = {
                    "id": i,
                    "model": model,
                    "planned": pause,
                    "pause": round((began - ended) / MINUTE, 3),
                    "first": first,
                    "second": second,
                }
                with LOG.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(row) + "\n")
                print(f"{len(saved())}/{len(plan())} saved: {pause} min", flush=True)
            else:
                i, model, pause = todo.pop()
                next_start = now + SPACING
                messages = [
                    {
                        "role": "user",
                        "content": base.text(random.Random(secrets.randbits(128)))
                        + "\n\nReply with the single word OK.",
                    }
                ]
                first, said, _, ended = ask(model, messages)
                messages += [
                    {"role": "assistant", "content": said},
                    {"role": "user", "content": "Question 2: reply with the single word OK."},
                ]
                heapq.heappush(
                    waiting, (ended + pause * MINUTE, i, model, pause, messages, first, ended)
                )
            errors = 0
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
            errors += 1
            code = getattr(error, "code", type(error).__name__)
            print(f"conversation {i}: failed ({code})", flush=True)
            if code in (
                401,
                402,
                403,
                429,
            ):  # quota or access: start nothing new, but finish the ones already waiting
                todo = []
            if errors >= MAX_ERRORS:
                raise base.Stop(
                    "stopped after repeated errors; run the same command later to fill in the rest"
                ) from None
    left = len(plan()) - len(saved())
    print(
        "all conversations done"
        if not left
        else f"{left} conversations missing; run the same command later to fill them in"
    )


def report(rows):
    """Per pause: conversations with a known cached count, the median cached share, and how many kept at least half."""
    out = []
    for pause in PAUSES:
        line = {"pause (min)": pause}
        for name in ("all", *base.MODELS):
            x = [
                s
                for r in rows
                if r["planned"] == pause
                and name in ("all", r["model"])
                and (s := base.share(r["second"])) is not None
            ]
            line[name] = (
                f"{statistics.median(x):.0%} ({sum(s >= 0.5 for s in x)} of {len(x)} kept it)"
                if x
                else "unknown"
            )
        out.append(line)
    return out


def main():
    mode = sys.argv[1] if len(sys.argv) == 2 else ""
    try:
        if mode == "run":
            run()
        elif mode == "report":
            rows = saved()
            first = [s for r in rows if (s := base.share(r["first"])) is not None]
            print(
                json.dumps(
                    {
                        "conversations": len(rows),
                        "first request, highest cached share": max(first, default=None),
                        "by pause": report(rows),
                    },
                    indent=1,
                )
            )
        else:
            print(__doc__)
    except base.Stop as stop:
        raise SystemExit(str(stop)) from None


if __name__ == "__main__":
    main()
