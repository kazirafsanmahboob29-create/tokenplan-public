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

- The gap appears at every time interval tested, in both samples.
- Its direction is expected, because a cache normally works only for the model that built it. The contribution is its size in real use, and that it repeats.
- **Open puzzle:** in the repeat, 71% of input was still cached within a minute of a switch. In exploratory checks, going back to a model used earlier explains part of it (79% cached on returns, 57% on first visits). Text shared between sessions, similar model names and a few large sessions do not explain the rest. The records show the model requested, not the one that served, so some changes of name may not be real changes of model.
- Switches are rare: each group rests on 20 to 99 sessions with a change. The first row above rests on 22 and the second on 79, so the second is the safer figure.
- It is an association in one gateway's traffic, not the causal cost of a switch.

To reproduce it, download the FreeInference release (see Data) and run `python code/cache_switching.py /path/to/release`. Every estimate and verdict matches the original analysis. The 95% intervals differ slightly, because the original order of random draws could not be repeated.

## In progress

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

Expected: 15 passed. The tests need no real data.

## Data

No data are stored here. Please get them from their authors and follow their licenses.

- Chutes trace: `harvardMadsys/chutes_metadata` on Hugging Face, CC BY 4.0. Nixon et al., "A Year in LLM Serving", arXiv:2608.13573.
- Agent sessions: `harvardMadsys/freeinference_agentic_trace` on Hugging Face, from Harvard MaDSys, CC BY 4.0. The exact version is named in `cache_switching.py`.

Results are reported as totals only. I do not try to identify any user.

## Use of AI

I used AI tools to write and check code, search for papers and draft text. I chose the questions and am responsible for everything here.

## License

Code: MIT. Text and tables: CC BY 4.0.
