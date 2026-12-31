# Third-service check on GitHub Copilot: plan

Status: REGISTERED by the author's commit of this file, before the result is computed. It is a robustness check on Sections 4.1 and 4.3 of the
switching paper, with its rules fixed first.

**Why.** Chutes does not record conversations, so the paper infers them from length. This release records sessions and turns. It also comes from a
third service, used by coding agents.

**Data.** Azure/AzurePublicDataset, release ghcp-coding-agent-2026, June 1 to 7, 2026, CC BY 4.0 (Liu et al., arXiv:2608.00101). A timestamp
marks the end of a call; its start is the timestamp minus its duration.

**Comparison.** The last call of each user turn against the first call of the next turn in the same session. This is where a person or the system can
change the model. Both calls succeeded and have valid cached counts, the second started after the first ended, and its input is not shorter, the rule
used for FreeInference. A missing cached count stays unknown. Pauses: under 1 minute, 1 to 5, 5 to 60, over 1 hour.

**Measure.** Cached tokens over input tokens on the second call: switch minus stay. 95% intervals resample sessions, 1,000 draws. Reported for any
switch, for models new to the session, and for returns to an earlier model. Groups under 20 sessions are hidden. Also, for stays, the cached share by
length of pause.

**How it will be read.** The main comparison is a model new to the session. The Chutes pattern is supported if the interval is below zero at every pause
under an hour. If not, the paper says so.

**Already known.** Liu et al. report 6% cached on average on the first call after a switch, and 52% across turn boundaries. Another user of the data
reports that caching collapses after about five minutes. So the sign is expected. The size at equal pauses is not known to us.

**Limits.** Model names are anonymized. Who chose the switch is not recorded. Switches often follow failed calls, but pairs with a failed call on
either side are left out here, so the results describe the rest.
