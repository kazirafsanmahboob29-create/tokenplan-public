# Cache reuse after a model switch

[The table](results/cache_switching.csv) reports two separate samples from the
[FreeInference agent trace](https://huggingface.co/datasets/harvardMadsys/freeinference_agentic_trace)
(Harvard MaDSys, CC BY 4.0). S3 covers six validation weeks. S3-R repeats the analysis
on nine other weeks selected in advance. [The script](code/cache_switching.py) lists
the release revision and exact weeks.

## Which requests count?

Within each weekly session, we pair consecutive requests in step order before
filtering. Requested model labels either differ (**change**) or match (**stay**).
Idle time runs from the earlier request’s end to the later request’s start.

We exclude pairs with missing labels or required timing, tied starts, overlap, or
missing token counts. For each request, cache reads must fall between zero and
total input. The later request needs positive input and, as a proxy for task
continuation, at least as much input as before.
`unrestricted_diff` drops only that last condition.

Gap ranges include the start and exclude the end, in seconds. A blank end means
no upper limit. We merge adjacent ranges when fewer than 20 sessions switch.
Each reported group needs at least 20 sessions. S3 combines gaps from 300 seconds
onward. S3-R keeps the split at 3,600 seconds. Bands count distinct sessions per
group and can overlap. The first S3-R band reflects 79 switching sessions.
Other S3-R rows retain the published 20–99 range.

## How to read the estimates

For each group, divide total cache-read tokens by total input tokens across
**later requests only**. These fractions are `s_change` and `s_stay`.
`diff` subtracts stay from change before rounding. Larger requests carry more
weight. `session_weighted_diff` instead averages each session’s share equally
within each group before subtracting.

The 95% percentile intervals use 1,000 bootstrap draws, resampling whole sessions
together across groups. The table preserves the original intervals. Public session
ordering can shift the endpoints slightly on rerun. Blank estimates or interval
bounds mean the published tables omitted them.

For cache share *s* and assumed relative cache price *r* (0.10 or 0.25),
the input rate relative to full price is *1 − s + rs*.
`M_obs` divides the change rate by the stay rate. `M_cold` assumes no cache reads
after a change. Both price remaining input at full rate and exclude output and
reasoning tokens.

## Limits

Switches were rare. A switch may coincide with a new task or context reset,
and the gateway records the requested label without identifying the
serving model. These comparisons describe one gateway’s traffic. They cannot
establish a causal switching cost or recover actual bills.
