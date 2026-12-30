# TokenPlan: how people choose and switch between AI models

Kazi Rafsan Mahboob, Math & Econ @ Dartmouth College

Independent research on the economics of AI usage, using large public records of real AI requests. **Work in progress.** Nothing here has been peer reviewed.

## Finding so far

**Switching AI models mid-session means losing most of what was cached.**

AI services store ("cache") the text a model has already read, so it can be reused faster and often at a lower price. That stored text belongs to one model. In real sessions from a gateway that offers many models, I compared requests that stayed with a model against requests that switched, within one minute of the previous request.

| Sample | Input read from cache, same model | After switching |
|---|---|---|
| First sample | 98% | 10% |
| Nine later weeks, tested after the rule was fixed | 99% | 71% |

- The gap appears at every time interval tested, in both samples.
- Its direction is expected, because a cache cannot move between models. The contribution is its size in real use, and that it repeats.
- It is an association in one gateway's traffic, not the causal cost of a switch.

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
| `code/chutes_extract.py` | Reduces 6.1 billion public AI requests to hourly totals, checking every file |
| `code/chutes_launch.py` | Builds a table of model use by user and day, and finds model launches |
| `code/launch_study.py` | Compares people who adopt a new model with similar people who do not. Method only: its result has not been opened |
| `code/tests/` | Tests on invented data |

The cache analysis code will be added after cleaning.

## Run the tests

~~~
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest -q code/tests
~~~

Expected: 12 passed. The tests need no real data.

## Data

No data are stored here. Please get them from their authors and follow their licenses.

- Chutes trace: `harvardMadsys/chutes_metadata` on Hugging Face, CC BY 4.0. Nixon et al., "A Year in LLM Serving", arXiv:2608.13573.
- Agent sessions: FreeInference traces from Harvard MaDSys, CC BY 4.0.

Results are reported as totals only. I do not try to identify any user.

## Use of AI

I used AI tools to write and check code, search for papers and draft text. I chose the questions and am responsible for everything here.

## License

Code: MIT. Text and tables: CC BY 4.0.
