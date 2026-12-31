# ruff: noqa: E501
"""A small randomized test of what happens to the cache when a conversation changes model, on FreeInference (free, no spend).

Rules: docs/cache_experiment_plan.md. Every conversation is new random text, so nobody can have cached it before. One request at a time.
Only counts are saved: no key, no replies. Needs TOKENPLAN_ALLOW_LIVE=1 and FREEINFERENCE_API_KEY in the environment or in .env.

    TOKENPLAN_ALLOW_LIVE=1 python code/cache_experiment.py check
    TOKENPLAN_ALLOW_LIVE=1 python code/cache_experiment.py run
    python code/cache_experiment.py report
"""

import json
import os
import random
import secrets
import statistics
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = "https://freeinference.org/v1"
LOG = Path("data/live/cache_experiment.jsonl")
MODELS = ("glm-5.3-flash", "deepseek-v4-flash", "qwen3.6-35b")
ALIAS = (
    "qwen3.6-35b",
    "claude-haiku-4-5",
)  # the service's guide says the second name is answered by the first model
PAUSE, WORDS, SEED, MAX_ERRORS = 4, 3000, 20261231, 3
SYLLABLES = "ba de fi go lu ma ne pi ro su ta ve wi zo ka le mi no pu ra".split()


class Stop(RuntimeError):
    """Ends the run without losing what was saved."""


def plan():
    """Every conversation as (kind, models in order), in random order fixed by the seed."""
    out = [("stay", (m, m)) for m in MODELS for _ in range(5)]
    out += [("switch", (a, b)) for a in MODELS for b in MODELS if a != b for _ in range(3)]
    out += [("two names", pair) for pair in (ALIAS, ALIAS[::-1]) for _ in range(6)]
    out += [("return", (a, b, a)) for a in MODELS for b in MODELS if a != b for _ in range(2)]
    random.Random(SEED).shuffle(out)
    return out


def text(rng):
    return " ".join("".join(rng.choices(SYLLABLES, k=rng.randint(2, 4))) for _ in range(WORDS))


def key():
    found = os.environ.get("FREEINFERENCE_API_KEY")
    if not found and Path(".env").is_file():
        for line in Path(".env").read_text(encoding="utf-8").splitlines():
            if line.startswith("FREEINFERENCE_API_KEY="):
                found = line.split("=", 1)[1]
    found = (found or "").strip().strip("\"'").removeprefix("Bearer ").strip()
    if not found:
        raise Stop("FREEINFERENCE_API_KEY was not found")
    return found


def call(path, body=None):
    if os.environ.get("TOKENPLAN_ALLOW_LIVE") != "1":
        raise Stop("set TOKENPLAN_ALLOW_LIVE=1 to allow live requests")
    request = urllib.request.Request(
        BASE + path,
        data=None if body is None else json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {key()}",
            "Content-Type": "application/json",
            "User-Agent": "tokenplan-research/1.0",
        },
    )
    with urllib.request.urlopen(request, timeout=180) as reply:
        return json.load(reply)


def counts(reply):
    """Token counts from one reply. A missing cached count stays unknown."""
    usage = reply.get("usage") or {}
    if float(usage.get("cost") or 0) > 0:
        raise Stop("the service reported a cost above zero")
    details = usage.get("prompt_tokens_details") or {}
    return {
        "input": usage.get("prompt_tokens"),
        "cached": details.get("cached_tokens"),
        "output": usage.get("completion_tokens"),
        "reasoning": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
        "answered by": reply.get("model"),
    }


def converse(models):
    """One conversation: the same text each time, plus the reply so far and a short new question."""
    messages, out = (
        [
            {
                "role": "user",
                "content": text(random.Random(secrets.randbits(128)))
                + "\n\nReply with the single word OK.",
            }
        ],
        [],
    )
    for i, model in enumerate(models):
        if i:
            time.sleep(PAUSE)
        started = time.time()
        reply = call(
            "/chat/completions",
            {"model": model, "messages": messages, "max_tokens": 64, "temperature": 0},
        )
        out.append({"model": model, "seconds": round(time.time() - started, 2), **counts(reply)})
        said = ((reply.get("choices") or [{}])[0].get("message") or {}).get("content") or "OK"
        messages += [
            {"role": "assistant", "content": said},
            {"role": "user", "content": f"Question {i + 2}: reply with the single word OK."},
        ]
    return out


def saved():
    return (
        [json.loads(line) for line in LOG.read_text(encoding="utf-8").splitlines()]
        if LOG.exists()
        else []
    )


def run():
    LOG.parent.mkdir(parents=True, exist_ok=True)
    done, errors = {row["id"] for row in saved()}, 0
    for i, (kind, models) in enumerate(plan()):
        if i in done:
            continue
        try:
            row = {"id": i, "kind": kind, "requests": converse(models)}
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
            errors += 1
            print(
                f"{i + 1}/{len(plan())} {kind}: failed ({getattr(error, 'code', type(error).__name__)})",
                flush=True,
            )
            if errors >= MAX_ERRORS or getattr(error, "code", None) in (401, 402, 403, 429):
                raise Stop(
                    "stopped; run the same command later to continue where it left off"
                ) from None
            time.sleep(20)
            continue
        errors = 0
        with LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        print(f"{i + 1}/{len(plan())} {kind}: saved", flush=True)
        time.sleep(PAUSE)
    print(
        "all conversations done"
        if len(saved()) == len(plan())
        else "some conversations failed; run again to fill them in"
    )


def share(request):
    return (
        None
        if request["cached"] is None or not request["input"]
        else request["cached"] / request["input"]
    )


def report(rows):
    """Cached share on the last request of each conversation, by kind."""
    out = {}
    for kind in ("stay", "switch", "two names", "return"):
        last = [share(r["requests"][-1]) for r in rows if r["kind"] == kind]
        known = [x for x in last if x is not None]
        out[kind] = {
            "conversations": len(last),
            "cached count reported": len(known),
            "median": statistics.median(known) if known else None,
            "lowest": min(known, default=None),
            "highest": max(known, default=None),
        }
    first = [x for x in (share(r["requests"][0]) for r in rows) if x is not None]
    out["first request (should be near zero)"] = statistics.median(first) if first else None
    s, n, stay = out["switch"]["median"], out["two names"]["median"], out["stay"]["median"]
    if (
        None in (s, n, stay)
        or stay < 0.5
        or min(out[k]["cached count reported"] for k in ("stay", "switch", "two names")) < 5
    ):
        out["verdict"] = "cannot tell"
    elif s < 0.1 and n >= 0.5:
        out["verdict"] = "two names for one model keep the cache; a real change of model loses it"
    elif s < 0.1 and n < 0.1:
        out["verdict"] = "two names do not keep the cache"
    else:
        out["verdict"] = "mixed"
    return out


def main():
    mode = sys.argv[1] if len(sys.argv) == 2 else ""
    try:
        if mode == "check":
            listed = sorted(m["id"] for m in call("/models")["data"])
            print("models your key can see:", ", ".join(listed))
            print(
                "needed but not listed:",
                ", ".join(m for m in {*MODELS, *ALIAS} if m not in listed) or "none",
            )
            print("one two-request test:", json.dumps(converse((MODELS[2], MODELS[2]))))
        elif mode == "run":
            run()
        elif mode == "report":
            print(json.dumps(report(saved()), indent=1))
        else:
            print(__doc__)
    except Stop as stop:
        raise SystemExit(str(stop)) from None
    except urllib.error.HTTPError as error:
        raise SystemExit(f"the service answered {error.code} {error.reason}") from None


if __name__ == "__main__":
    main()
