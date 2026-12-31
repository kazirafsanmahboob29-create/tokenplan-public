# TokenPlan: how people choose and switch between AI models

Kazi Rafsan Mahboob, Math & Econ @ Dartmouth College

Independent research on the economics of AI usage, using large public records of real AI requests. **Work in progress.** Nothing here has been peer reviewed.

## Finding so far

**Requests that follow a switch of AI model mid-session read far less from the cache.**

AI services store ("cache") the text a model has already read, so it can be reused faster and often at a lower price. That stored text normally works only for the model that built it. In real sessions from a gateway that offers many models, I compared requests that stayed with a model against requests that switched, within one minute of the previous request.

| Sample | Input read from cache, same model | After switching |
|---|---|---|
| First sample | 98% | 10% |
| Nine other weeks, tested after the rule was fixed | 99% | 71% |

- **Earlier work:** Liu et al. (arXiv:2608.00101) measured this loss first and at far larger scale. On GitHub Copilot, only 6% of input is cached on the first request after a switch. My study adds a comparison with staying after the same length of pause, on another service, repeated on data set aside in advance.
- The gap appears at every time interval tested, in both samples.
- Its direction is expected, because a cache normally works only for the model that built it. The contribution is the comparison at equal pauses, and that the gap repeats.
- **Open puzzle:** in the repeat, 71% of input was still cached within a minute of a switch. In exploratory checks, going back to a model used earlier explains part of it (79% cached on returns, 57% on first visits). Text shared between sessions, similar model names and a few large sessions do not explain the rest. Nor do makers' own documents show any of the 52 pairs of model names to be one model under two names. But the service itself answers some model names with a different model, so some changes of name may not have been changes of model. If so, the true loss is larger than the second row suggests.
- **In tokens:** in the repeat, the typical request one to five minutes after a switch to a different model carried about 38,500 uncached tokens, against about 410 when the model stayed the same. This check is also exploratory.
- Switches are rare: each group rests on 20 to 99 sessions with a change. The first row above rests on 22 and the second on 79.
- It is an association in one gateway's traffic, not the causal cost of a switch.

**Read the paper:** [interactive version](https://kazirafsanmahboob29-create.github.io/tokenplan-public/) or [PDF](docs/switching_paper.pdf). Definitions are in [METHODS.md](METHODS.md), and the estimates are in [results/cache_switching.csv](results/cache_switching.csv).

To reproduce it, download the FreeInference release (see Data) and run `python code/cache_switching.py /path/to/release`. Every estimate and verdict matches the original analysis. The 95% intervals differ slightly, because the original order of random draws could not be repeated.

## Use it: switch or stay?

`code/switch_or_stay.py` turns the finding into a rule. Give it the length of your conversation, how many requests are left and two models' prices, and it says whether switching pays off on cost alone.

~~~
python code/switch_or_stay.py --context 80000 --calls 10 --stay 3 0.30 15 --move 1 0.10 5
~~~

With invented prices and an 80,000-token conversation:

| The new model is | Switching pays off after |
|---|---|
| 67% cheaper | 1 to 3 more requests |
| 17% cheaper | 8 to 22 more requests |

The range covers how much stayed cached in my two samples (10% to 71%). It ignores quality, speed and retries. Published routing systems, such as Relay-Router (arXiv:2612.10269), also weigh this cost automatically; this is a small, transparent version you can check by hand.

## In progress

- **Does the finding hold on a second service?** A larger test is being prepared. No result yet.
- **Do real users respond to that cost?** Whether people switch less when a switch loses more. Feasibility stage; no result yet.
- **Do AI hosts react to each other's prices?** Rules were fixed before the outcome was seen. A second sample is due in January 2027.

## How I work

1. Write down the question, the data and what each possible result would mean.
2. Test the method on invented data: it should find an effect I planted, and find nothing when nothing is there.
3. Have a second program written separately, and check that the two agree.
4. Fix the rules, then look at the real result once.
5. Report unclear and null results like any other.

I have dropped more ideas than I have kept, usually because the answer was obvious, true by construction, or already published.

## What is in this repository

| File | What it does |
|---|---|
| `code/cache_switching.py` | Reproduces the finding above from the public session data |
| `code/switch_or_stay.py` | Works out whether switching models mid-task pays off |
| `code/chutes_extract.py` | Reduces 6.1 billion public AI requests to hourly totals, checking every file |
| `code/chutes_launch.py` | Builds a table of model use by user and day, and finds model launches |
| `code/launch_study.py` | Compares people who adopt a new model with similar people who do not. Method only: its result has not been opened |
| `code/tests/` | Tests on invented data |

## Run the tests

~~~
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest -q code/tests
~~~

Expected: 21 passed. The tests need no real data.

## Data

No data are stored here. Please get them from their authors and follow their licenses.

- Chutes trace: `harvardMadsys/chutes_metadata` on Hugging Face, CC BY 4.0. Nixon et al., "A Year in LLM Serving", arXiv:2608.13573.
- Agent sessions: `harvardMadsys/freeinference_agentic_trace` on Hugging Face, from Harvard MaDSys, CC BY 4.0. The exact version is named in `cache_switching.py`.

Results are reported as totals only. I do not try to identify any user.

## Use of AI

I used AI tools to write and check code, search for papers and draft text. I chose the questions and am responsible for everything here.

## License

Code: MIT. Text and tables: CC BY 4.0.
