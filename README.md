# The price of switching AI models mid-task

Kazi Rafsan Mahboob, Math & Econ @ Dartmouth College

**Read it:** [interactive paper](https://kazirafsanmahboob29-create.github.io/tokenplan-public/) or [PDF](docs/switching_paper.pdf). Working paper, not peer reviewed.

When an AI agent changes models in the middle of a task, the new model usually has to read the whole conversation again. This project measures that cost, tests what causes it, and works out when a switch is worth it.

## What I found

**1. In real use, people who switch lose cached text.** Share of input read from cache within a minute of the last request:

| Sample | Same model | After a change of model name |
|---|---|---|
| First, 2,995 sessions | 98% | 10% |
| Second, 10,961 sessions, rules fixed in advance | 99% | 71% |

The gap appears at every length of pause in both samples. Switches are rare: each group has 20 to 99 sessions with one. Liu et al. ([arXiv:2608.00101](https://arxiv.org/abs/2608.00101)) measured this loss first and at a larger scale, on GitHub Copilot. I compare people who switched with people who paused as long and stayed.

**2. In an experiment, a real switch lost all of it.** I sent new made-up text to the same service in random order:

| What I did | Conversations | Median share cached |
|---|---|---|
| Stayed with the model | 15 | 99% |
| Switched to a different model | 18 | 0%, every time |
| Used a second name for the same model | 12 | 99% (one of the 12 read nothing from cache) |
| Switched away and came straight back | 12 | 99% |

This service can answer two names with one model, and its replies give only the name that was asked for. So a change of name in its records is not always a change of model.

The 71% above is only partly explained. In exploratory checks, 79% was cached when people went back to a model used earlier in the session, and 57% on a first visit. The second name I tested does not appear among the switches in those records, so the rest is still an open question.

**3. In a long conversation, the cached price matters most.** GLM 5.3 on Amazon Bedrock costs less than GPT-6.2 Sol for input and for output. At 80,000 tokens it costs 78% more per request, because its cached input costs three times as much (list prices, December 2026). At the prices of GLM's own maker, Z.ai, the difference is 48%.

## Use it

`code/switch_or_stay.py` says whether moving to another model pays off on cost alone. Prices are dollars per million tokens: input, cached input, output.

~~~
python code/switch_or_stay.py --context 80000 --calls 10 --stay 2 0.10 10 --move 1 0.05 5
~~~

## Files

| File | What it does |
|---|---|
| `code/cache_switching.py` | Reproduces the first finding from public session data |
| `code/cache_experiment.py` | Runs the experiment. Needs a free FreeInference key |
| `results/` | Estimates from the records, and token counts for every request in the experiment |
| `code/switch_or_stay.py` | The break-even calculation behind the paper |
| `code/chutes_*.py`, `code/launch_study.py` | Tools for a second, larger dataset. No result from them is reported here |
| `site/` | Source of the interactive paper |
| `METHODS.md` | Definitions, exclusions and limits |

Run the tests with `pip install -r requirements.txt` and `pytest -q code/tests`. Expected: 21 passed.

## Limits

The first finding is an association: people may switch because they are starting something new. The experiment covers one service, three models and one day, with seconds between requests. The price comparison counts cost only, not quality, speed or retries.

## Data and credits

- FreeInference agentic trace, Harvard MaDSys, CC BY 4.0: `harvardMadsys/freeinference_agentic_trace` on Hugging Face. No copy is stored here.
- I report totals only and do not try to identify any user.
- I used AI tools to write and check code, find papers and draft text. The questions and any mistakes are mine.

Code: MIT. Text and tables: CC BY 4.0. Third-party parts of the site are listed in `site/THIRD_PARTY.md`.
