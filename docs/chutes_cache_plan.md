# Second-service cache test: plan (v2)

Status: REGISTERED by the author's commit of this file, before any cached share after a change of model was computed on the Chutes trace.
Decision D75 (proposed): this test extends S3 and S3-R to a second service. Version 1 was reviewed on 2026-12-30
(docs/codex_reports/chutes_cache_audit_referee.md); section 8 lists what changed.

## 1. Question
On a second AI service, how much less input is read from cache on a request to a new model than on a request to the same model, when the two requests come
from one user, follow each other, and look like one conversation?

The sign is expected. The size is not known: the first study found 10% cached within a minute of a switch in one sample and 71% in the other, from
22 and 79 sessions. This test can also show whether going back to a recent model keeps the cache.

## 2. Data
`harvardMadsys/chutes_metadata` (CC BY 4.0; arXiv:2608.13573), revision and file hashes in SOURCE.json. Trace days 290 to the end, 2026-01-26 to
2026-04-12. Cached tokens are recorded from day 298, 2026-02-03. Completed text requests to publicly named models; hosting labels are removed, so
re-hosted copies count as one model. Users with over 1,000 such requests on any trace day are left out, because many are resellers or programs
that mix conversations. This also removes some real heavy users. A model is left out as the later request if fewer than 1% of its requests with a
recorded cached count have any cached tokens, since its zeros may mean "not recorded". Results therefore describe models that report cache use.

## 3. Which requests are compared
Two requests in a row by one user, with cached counts between zero and total input on both, the later one starting after the earlier one ended.
Pause: under 1 minute, 1 to under 5, 5 to under 60, 60 minutes or more.

The trace has no conversation ids. **Main rule:** the later input is at least as long as the earlier one, and longer by no more than the earlier output
plus 2,000 tokens. A missing output count is treated as zero. Such pairs *look like* one conversation. Some are not, and some real ones are missed.
- **Stay:** same model.
- **Switch:** another model, with no observed use by this user in the 24 hours before. A model used at the same moment counts as used. Use can be missed
  if it was heavy, unnamed, incomplete, or before user ids changed on about day 323.

## 4. Measure
Cached share = cached tokens over input tokens on the later requests. **Gap = switch minus stay** for each pause. 95% intervals: percentiles of 1,000
bootstrap draws that reweight users (Poisson, seed 20261230), pointwise. Groups with under 20 users on either side are hidden.

**Verdict,** checked in this order over pauses with 100 or more users on each side: **untestable** if there are none; **holds** if every interval is below
zero; **does not hold** if any gap is zero or above; **mixed** otherwise.

**Size** is reported as measured, with no cutoff. Because a cache can fade at different speeds on different services, the share kept, switch divided by
stay, is reported beside the gap. A cache that served only the model that built it would give a switch share of zero.

**Reported with the same prominence:** the first study's length rule (later input not shorter, any switch); returns to a model used in the past 24
hours; each user counted equally; the gap against staying on the same new model, for models present on both sides; median uncached tokens (from a histogram,
within about 2%).

## 5. How each result will be described
- **Share kept near zero:** a new model reads almost nothing from cache on this service. The first study's 71% was not typical of both services.
- **Share kept well above zero:** some input is cached even at a model new to the user. The data cannot say why.
- **Returns above first visits:** going back to a recent model keeps more of the cache.
- **Untestable or mixed:** reported as such.

These are statements about recorded cache reads. They are not statements about bills, about why people switched, or about what a switch causes.

## 6. Limits
Conversations are inferred. Users who switch may differ from those who stay, and may choose models that cache less; the same-new-model comparison speaks
to the second point only. The trace names the model requested. Caches depend on which machine answers, which is not used here.

## 7. Checks before the result opens
| Check | Result |
|---|---|
| Unit tests | 8 passed |
| Second program | `chutes_cache_compare.py`: AGREE on 12 invented services, after the data are loaded. It does not test the loading step |
| Loading step | self-test passed in job 11607688 |
| Data prepared | job 11607688: 104,722,151 requests by 61,116 users; main-rule switches by pause 20,195, 25,804, 16,807 and 11,856. The run stops if these differ |

## 8. What was known or changed before registration
- **Seen:** S3, S3-R and the checks on them; the author's own FreeInference experiment of 2026-12-31 (switch 0%, return 99%); counts of users and switches
  on Chutes; and, on 2026-12-31, the cached share for users who **kept** the same model by length of pause (job 11613182): 42% under one minute, 20% at 1 to
  2 minutes, 12% at 2 to 5, 6% at 5 to 10, about 1% after an hour. The gap under one minute therefore cannot exceed about 42 points. No cached share after a
  switch or return has been seen.
- **Changed after the review:** requests "look like" one conversation (finding 1); outcomes worded as cache reads only (2); limits of the 24-hour rule stated
  (3); the run is tied to the prepared data by its counts (5); destination mix (6), the approximate comparison with the first study (7), verdict order and
  size (8), the 1% screen (9), the daily cap and missing output (10). The memory concern (4) does not arise with 61,116 users.
