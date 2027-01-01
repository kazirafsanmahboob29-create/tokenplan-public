# Cache timing experiment on FreeInference: plan

Status: REGISTERED by the author's commit of this file, before the first request of the `run` step. Free, no spend, invented text only. It extends
docs/cache_experiment_plan.md and uses the same approval (D75, D50 rules).

**Question.** In the usage records, 80% of input was still cached on FreeInference after pauses of 5 to 60 minutes, but those users chose their own
pauses. How much is still cached when the pause is set at random and everything else is the same?

**Design.** 120 conversations: three models, eight pauses (1, 3, 6, 10, 15, 30, 60 and 120 minutes), five of each, in random order. Each begins with about
3,000 new random words. After the pause, the same model gets the same text, its reply and one short question. New conversations start 20 seconds apart,
so a second request can be up to about a minute late; the real pause is saved.

**Reported.** For each pause, over all models and for each model: the median cached share, and how many conversations kept at least half. A missing cached
count stays unknown. There is no pass or fail. With five conversations per model and pause, differences between models are only suggestive.

**Limits.** One service and one night, when it may be less busy than in the day, so caches may last longer than usual. Short text. The other
conversations of this experiment use the same cache.
