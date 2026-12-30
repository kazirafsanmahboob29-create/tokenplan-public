"""Switch or stay? Compares the cost of finishing a task on the current AI model with moving it to another one.

A model that looks cheaper can cost more in the middle of a task, because the new model must read the whole conversation again at full price.
This works out how many more requests it takes for a switch to pay for itself. It counts cost only: not quality, speed or retries.

    python switch_or_stay.py --context 80000 --calls 10 --new 1500 --output 500 --stay 3 0.30 15 --move 1 0.10 5

Prices are dollars per million tokens, in the order input, cached input, output. The example prices are invented.
"""

import argparse
from dataclasses import dataclass

# Share of the conversation still cached on the first request after a switch: the two samples in results/cache_switching.csv, under one minute.
KEPT_LOW, KEPT_HIGH = 0.10, 0.71
STAYING = 0.99  # share of the conversation read from cache when the model stays the same, same source


@dataclass(frozen=True)
class Price:
    """Dollars per million tokens. Reasoning tokens are billed at the output price unless given."""

    input: float
    cached: float
    output: float
    reasoning: float | None = None

    def __post_init__(self):
        if min(self.input, self.cached, self.output, self.reasoning or 0) < 0:
            raise ValueError("prices cannot be negative")


@dataclass(frozen=True)
class Task:
    """What is left to do. context: tokens in the conversation now. The rest are per request."""

    context: int
    new: int
    output: int
    reasoning: int = 0

    def __post_init__(self):
        if min(self.context, self.new, self.output, self.reasoning) < 0:
            raise ValueError("token counts cannot be negative")


def costs(task, price, calls, first_kept, later_kept=STAYING):
    """Dollar cost of each remaining request. The conversation grows by the new input and the output each time."""
    if not (0 <= first_kept <= 1 and 0 <= later_kept <= 1):
        raise ValueError("cached shares must be between 0 and 1")
    reasoning, out = price.output if price.reasoning is None else price.reasoning, []
    for j in range(calls):
        before = task.context + j * (task.new + task.output)
        cached = before * (first_kept if j == 0 else later_kept)
        out.append((cached * price.cached + (before - cached + task.new) * price.input + task.output * price.output + task.reasoning * reasoning) / 1e6)
    return out


def break_even(task, stay, move, kept, limit=1000):
    """Fewest remaining requests at which switching costs no more in total, or None within `limit`."""
    total = 0.0
    for j, (a, b) in enumerate(zip(costs(task, stay, limit, STAYING), costs(task, move, limit, kept), strict=True), 1):
        total += b - a
        if total <= 1e-12:
            return j
    return None


def advise(task, stay, move, calls):
    """Advice that holds at both ends of the observed range of cache kept after a switch, or 'depends'."""
    a = sum(costs(task, stay, calls, STAYING))
    worst, best = (sum(costs(task, move, calls, k)) for k in (KEPT_LOW, KEPT_HIGH))
    return {"advice": "switch" if worst < a else "stay" if best >= a else "depends", "cost of staying": a, "cost of switching, little kept": worst,
            "cost of switching, much kept": best, "pays off after, little kept": break_even(task, stay, move, KEPT_LOW),
            "pays off after, much kept": break_even(task, stay, move, KEPT_HIGH)}


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--context", type=int, required=True, help="tokens in the conversation now")
    p.add_argument("--calls", type=int, required=True, help="requests you expect to make before the task is done")
    p.add_argument("--new", type=int, default=1500, help="new input tokens per request")
    p.add_argument("--output", type=int, default=500, help="output tokens per request")
    p.add_argument("--reasoning", type=int, default=0, help="reasoning tokens per request")
    for name in ("stay", "move"):
        p.add_argument(f"--{name}", type=float, nargs=3, required=True, metavar=("INPUT", "CACHED", "OUTPUT"))
    a = p.parse_args()
    r = advise(Task(a.context, a.new, a.output, a.reasoning), Price(*a.stay), Price(*a.move), a.calls)
    print(f"Advice on cost alone: {r['advice'].upper()}")
    for key in ("cost of staying", "cost of switching, little kept", "cost of switching, much kept"):
        print(f"  {key}: ${r[key]:.4f}")
    for key in ("pays off after, little kept", "pays off after, much kept"):
        print(f"  {key}: {'never within 1,000 requests' if r[key] is None else f'{r[key]} requests'}")


if __name__ == "__main__":
    main()
