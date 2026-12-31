# The price of switching AI models mid-task

Kazi Rafsan Mahboob, Math & Econ @ Dartmouth College

**Read it:** [interactive paper](https://kazirafsanmahboob29-create.github.io/tokenplan-public/) or [PDF](docs/switching_paper.pdf). Working paper, not peer reviewed.

When an AI agent changes models in the middle of a task, the new model usually has to read the whole conversation again. This project measures that cost on two services, tests what causes it, and works out when a switch is worth it.

## Results

**1. Users who switch lose cached text.** Share of input read from cache within a minute of the last request:

| Records | Same model | After a switch | Switching group |
|---|---|---|---|
| Chutes | 42% | 0.5% | 9,696 users |
| FreeInference, first sample | 98% | 10% | 22 sessions |
| FreeInference, second sample | 99% | 71% | 79 sessions |

The rule for Chutes was fixed before the result was seen. It required a loss at every pause, and by that rule the pattern **does not hold**: after an hour, about 1% was cached whether or not the model changed. Under an hour, the loss appears in every group. The 71% looks unusual and is only partly explained.

Liu et al. ([arXiv:2608.00101](https://arxiv.org/abs/2608.00101)) documented this loss earlier, on GitHub Copilot. I compare switches with pauses of similar length.

**2. The change of model is the cause.** In a controlled experiment on FreeInference, staying kept 99% of the input cached, a real switch kept 0% in all 18 conversations, a second name for the same model kept 99% (11 of 12 conversations), and coming straight back kept 99%.

**3. The cost fades, at a speed that depends on the service.** On Chutes, less than 6% was cached after five minutes. On FreeInference, 80% was still cached after 5 to 60 minutes.

**4. For agents that reuse most of their input, the cached price can decide which model is cheaper.** GLM 5.3 on Amazon Bedrock costs less than GPT-6.2 Sol for input and output. With 80,000 tokens of conversation, 99% of it cached, it costs 78% more per request. Below about two-thirds cached, it is cheaper. List prices, December 2026.

## Use it

~~~
python code/switch_or_stay.py --context 80000 --calls 10 --stay 2 0.10 10 --move 1 0.05 5
~~~

Prices are dollars per million tokens: input, cached input, output. The answer counts cost only.

## Files

| Path | What it is |
|---|---|
| `code/cache_switching.py` | FreeInference records: result 1 |
| `code/chutes_cache.py`, `chutes_cache_run.py`, `cache_feasibility.py` | Chutes records: result 1 |
| `code/cache_experiment.py` | The experiment: result 2. Needs a free FreeInference key |
| `code/cache_fade.py` | Cache decay on Chutes: result 3 |
| `code/switch_or_stay.py` | The cost calculation: result 4 |
| `docs/*_plan.md` | Rules fixed before the experiment and the Chutes result |
| `results/` | Estimates, and token counts for every request in the experiment |
| `code/chutes_extract.py`, `chutes_launch.py`, `launch_study.py` | Supporting tools. No launch-study result is reported here |
| `METHODS.md` | Definitions and exclusions for the FreeInference records |
| `site/` | Source of the interactive paper |

Run the tests with `pip install -r requirements.txt` and `pytest -q code/tests`. Expected: 29 passed.

## Data and credits

- FreeInference agentic trace (Harvard MaDSys) and Chutes metadata (Nixon et al., arXiv:2608.13573), both CC BY 4.0, on Hugging Face under `harvardMadsys`. No copies are stored here.
- I report totals only and did not try to identify any user.
- I used AI tools to write and check code, find papers and draft text. The questions and any mistakes are mine.

Code: MIT. Text and tables: CC BY 4.0. Third-party parts of the site are listed in `site/THIRD_PARTY.md`.
