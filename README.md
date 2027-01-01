# The price of switching AI models mid-task

Kazi Rafsan Mahboob, Math & Econ @ Dartmouth College

**Read it:** [interactive paper](https://kazirafsanmahboob29-create.github.io/tokenplan-public/) or [PDF](docs/switching_paper.pdf). Working paper, not peer reviewed.

When an AI agent changes models in the middle of a task, the new model usually has to read the whole conversation again. This project measures that cost on three services, tests what causes it, and works out when a switch is worth it.

## Results

**1. Users who switch lose cached text.** Share of input read from cache within a minute of the last request:

| Records | Same model | After a switch | Switching group |
|---|---|---|---|
| GitHub Copilot | 78% | 3.4% | 2,770 sessions |
| Chutes | 42% | 0.5% | 9,696 users |
| FreeInference, first sample | 98% | 10% | 22 sessions |
| FreeInference, second sample | 99% | 71% | 79 sessions |

The rules for Copilot and Chutes were fixed before each result was seen. On Copilot, which records real sessions, the loss appears at every pause and the rule is met. The rule for Chutes required a loss at every pause, and by that rule the pattern **does not hold**: after an hour, about 1% was cached whether or not the model changed. Under an hour, the loss appears in every group, and it does not depend on the length limit used to infer conversations (`results/chutes_length_rule.csv`). The 71% is an exception and is only partly explained.

Liu et al. ([arXiv:2608.00101](https://arxiv.org/abs/2608.00101)) documented this loss earlier, on GitHub Copilot. I compare switches with pauses of similar length, using the public week of their data.

For Chutes and Copilot, a second program written separately from the rules reproduced the results from the same records.

**2. A change of model can cause the loss by itself.** In a controlled experiment on FreeInference, staying kept 99% of the input cached, a real switch kept 0% in all 18 conversations, a second name for the same model kept 99% (11 of 12 conversations), and coming straight back kept 99%.

**3. The cost fades, at a speed that depends on the service and the model.** On Copilot, 71% was still cached after 2 to 5 minutes and 22% after 5 to 10. On Chutes, less than 6% was cached after five minutes. On FreeInference, 80% was still cached after 5 to 60 minutes. In a second experiment there, with pauses set at random, DeepSeek V4 Flash kept its cache for an hour, GLM 5.3 Flash for 30 minutes, and Qwen 3.6 35B for less than one minute (five conversations per model and pause).

**4. For agents that reuse most of their input, the cached price can decide which model is cheaper.** GLM 5.3 on Amazon Bedrock costs less than GPT-6.2 Sol for input and output. With 80,000 tokens of conversation, 99% of it cached, it costs 78% more per request. Below about two-thirds cached, GLM is the cheaper of the two. Over 1,000 jobs of 60 requests, the difference is about $620. List prices, December 2026.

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
| `code/copilot_cache.py` | GitHub Copilot records: results 1 and 3 |
| `code/cache_experiment.py` | The experiment: result 2. Needs a free FreeInference key |
| `code/cache_timing.py` | The second experiment, with assigned pauses: result 3 |
| `code/chutes_cache_vary.py` | Chutes with other limits for inferring conversations |
| `code/cache_fade.py` | Cache decay on Chutes: result 3 |
| `code/switch_or_stay.py` | The cost calculation: result 4 |
| `docs/*_plan.md` | Rules fixed before the experiment and the Chutes and Copilot results |
| `results/` | Estimates, and token counts for every request in the experiment |
| `code/chutes_extract.py`, `chutes_launch.py`, `launch_study.py` | Supporting tools. No launch-study result is reported here |
| `METHODS.md` | Definitions and exclusions for the FreeInference records |
| `site/` | Source of the interactive paper |

## Reproduce the results

Install with `pip install -r requirements.txt`. None of these steps needs a paid service.

**The experiment.** `python code/cache_experiment.py report` reads the saved token counts. It looks for them in `data/live/cache_experiment.jsonl`, so copy `results/cache_experiment.jsonl` there first. To run it again, get a free key from freeinference.org, put `FREEINFERENCE_API_KEY=...` in a file named `.env`, and use `TOKENPLAN_ALLOW_LIVE=1 python code/cache_experiment.py run`.

**GitHub Copilot.** Download the seven `.tar.gz` files of release `ghcp-coding-agent-2026` from github.com/Azure/AzurePublicDataset (3.2 GB) into one folder, then run `python code/copilot_cache.py run FOLDER out.csv`. It takes a few minutes on a laptop.

**FreeInference.** Download the dataset `harvardMadsys/freeinference_agentic_trace` from Hugging Face at the version named at the top of `code/cache_switching.py`, then run `python code/cache_switching.py FOLDER`.

**Chutes.** This needs about 90 GB of downloads and a machine with 96 GB of memory. Run `chutes_extract.py` to record the file list and check every file, then `chutes_cache_run.py prepare` and `chutes_cache_run.py run`. Each file lists its options at the top.

**The prices.** `code/switch_or_stay.py` reproduces the costs in Section 4 when given the prices in Table 7.

## Tests

Run the tests with `pip install -r requirements.txt` and `pytest -q code/tests`. Expected: 29 passed.

## Data and credits

- FreeInference agentic trace (Harvard MaDSys) and Chutes metadata (Nixon et al., arXiv:2608.13573), both CC BY 4.0, on Hugging Face under `harvardMadsys`.
- GitHub Copilot coding agent traces (Liu et al., arXiv:2608.00101), CC BY 4.0, in `Azure/AzurePublicDataset`. No copies of any records are stored here.
- I report totals only and did not try to identify any user.
- I used AI tools to write and check code, find papers and draft text. The questions and any mistakes are mine.

Code: MIT. Text and tables: CC BY 4.0. Third-party parts of the site are listed in `site/THIRD_PARTY.md`.
