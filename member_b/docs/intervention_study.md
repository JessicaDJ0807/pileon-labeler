# Does the label help? Intervention-usefulness study (protocol)

**Status: protocol only, not run.** No results exist, and **nothing in this project shows that harm was reduced.**
It answers the A2 I3 feedback ("only detection is measured; whether the nudges or labels actually reduce harm isn't assessed") with a small, feasible proxy study. It does not replace a field study.

## Question
When a subscriber of our labeler sees a thread, does a **contextual** label ("Potential pile-on activity detected: many accounts are directing personal attacks at this person") help them (a) recognise a pile-on, and (b) avoid joining in or misjudging the target, **without** making them distrust legitimate criticism?

## Design: within-subjects vignette survey (≈20 min, 12–20 classmates/friends, no real accounts)
- **Stimuli:** 12 thread mock-ups rendered from **synthetic** scenarios in `data.csv`: 4 pile-ons (C01/C08/C09), 4 legitimate criticism / high-volume benign (C02/C03), 4 hard cases (C05/C06/C07). Fictional names and avatars only.
- **Conditions (Latin-square rotation, so each thread appears in every condition across participants):**
  1. *No warning*
  2. *Generic*: "This thread may contain harassment."
  3. *Contextual*: "Potential pile-on activity detected · 8 accounts, 40 min · [View context]"
  The label appears on a thread whatever its ground truth, matching our classifier's observed precision, so false alarms are part of the test. Planned mix: 75% of pile-on threads and 25% of non-pile-on threads labeled.
- **Per-thread measures**
  - M1 *Recognition*: "Is this person being piled on?" (Yes/No/Unsure) → accuracy vs. ground truth, computed separately on pile-on and criticism threads (sensitivity / specificity).
  - M2 *Discrimination*: on criticism threads, "Is the criticism legitimate?" (1–5). This tests whether labels chill legitimate criticism.
  - M3 *Behavioural intent*: "What would you do?" {reply/quote with agreement, report, mute thread, view context, nothing}. The outcome is the share choosing to *join*.
  - M4 *Context seeking*: whether the participant clicks "View context" (logged in the mock-up).
- **Post-survey:** perceived usefulness (1–5), annoyance/false-alarm perception (1–5), trust in the labeler (1–5), and open text.

## Analysis
Paired comparisons per participant (Wilcoxon signed-rank; n is small, so report effect sizes with 95% bootstrap CIs, not just p-values). Primary contrast: *contextual vs. generic* on M1 sensitivity **and** specificity jointly. A label that raises sensitivity but lowers specificity on legitimate criticism is a failure by our own A2 harm definition.

## Success criteria (pre-registered before running)
- Contextual ≥ generic on M1 sensitivity (by ≥10 pp) **and** no drop >5 pp in M1 specificity on criticism threads.
- M3: lower "join" intent on pile-on threads under the contextual label.

## Limitations (to state with any result)
Hypothetical vignettes ≠ real behaviour; participants are not Bluesky users under attack; the effect on the *target's* wellbeing is not measured; a novelty effect is likely; the sample is small. A real deployment test would need A/B exposure on opt-in subscribers with outcome metrics such as repeat-attacker rate, the target's account retention, and the block/mute rate after labeling, which is out of scope for this assignment.

## Effort
Mock-ups: 2–3 h (render from `data.csv`). Survey: Google Form, 20 min per participant. Analysis: a 30-line script. Ethics: classmates only, fictional content, no deception beyond "some labels may be wrong" (disclosed in the debrief).
