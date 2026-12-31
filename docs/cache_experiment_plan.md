# Cache experiment on FreeInference: plan

Status: REGISTERED when the author commits this file, before the first live request of the `run` step. Proposed decision D75: FreeInference
(`freeinference.org`, run by Harvard MaDSys) is approved as a free public API under D50 for this experiment only, at no cost, with invented text.

**Question.** S3-R found 71% of input still cached within a minute of a change of model name. The service's guide says it answers some model
names with another model. Does the cache survive when two names lead to one model, and is it lost when the model really changes?

**Design.** 57 conversations, 126 requests, in random order fixed by a seed. Each starts with about 3,000 new random made-up words, so no one can
have cached it. The next request repeats it, adds the reply and one short question, about 4 seconds later.

| Kind | Conversations | Models |
|---|---|---|
| Stay | 15 | the same model twice |
| Switch | 18 | one of three models, then another |
| Two names | 12 | `qwen3.6-35b` and `claude-haiku-4-5`, both orders |
| Return | 12 | first model, another, then the first again |

**Measure.** Cached share of input on the last request. Medians by kind. A missing cached count stays unknown.

**Reading, fixed now**
- Switch under 10% and two names 50% or more: two names for one model keep the cache; a real change of model loses it.
- Both under 10%: two names do not explain S3-R.
- Stay under 50%, or fewer than 5 known counts in stay, switch or two names: cannot tell.
- Anything else: mixed. Returns are reported beside this, without a rule.

**Limits.** One service, today, three models, short invented text. It can show how names and caches work here now. It cannot show which names
were mapped to which models when the S3-R data were recorded.

**Care.** One request at a time. Stops on a quota or access error and can continue another day. The service logs and may publish prompts, so only
random words are sent. Saved: counts, times and model names. Not saved: the key or replies.
