# MLS Lambda logic contract — observed implementation

**Status:** audit baseline, not a new formula approval. This document records what the current code does so statistical validation can test it. It does not declare that every parameter is optimal.

## 1. Scope

The current competition engine is MLS, league ID 253. The active engine estimates expected home and away goals per match (Lambda). It is not, by itself, a full match-outcome or betting-probability product.

## 2. Authoritative inputs

The active formula reads completed MLS match history synchronized from the Elefant source into the isolated Lambda PostgreSQL database.

A match is eligible for the active goal history, regardless of `competition_phase`, when:
- status is `FT`, `AET` or `PEN`;
- match date, home and away team IDs, and both goal values exist;
- both team IDs are different;
- both goal values are non-negative integers.

Stored match scores are used; penalty-shootout kicks are not included as match goals.

ASA game xG and Elefant `match_stats.expected_goals` are stored as separate experimental sources. Neither is currently an input to the active formula. They must not be silently merged or substituted for one another; each source retains its own provenance and coverage.

## 3. Time boundary

All match-day comparisons use the UTC calendar date.

For a historical fixture, the engine processes all matches from the same UTC date as one batch. Predictions for that batch are calculated before any result from that date is added to history.

For a scheduled fixture, only valid FT matches with a UTC date strictly earlier than the fixture's UTC date are eligible. Earlier kickoffs on the same calendar date are intentionally excluded.

This is a conservative anti-leakage rule. It is not a claim that same-day results could never be available before a later kickoff.

## 4. Active formula

Active version: `mls-lambda-w20-p8-v1`

- Team history window: at most 20 observations per team and venue category.
- Prior strength: 8 league-average matches.
- Minimum team samples: at least 3 observations in each of the four required categories.
- Minimum league history: at least 30 prior completed matches.
- League home and away averages: cumulative averages over all eligible prior FT history, not a rolling 12-month average.

For a team, the smoothed rate is:

`rate = (sum(last up to 20 venue-specific observations) + 8 × league_average) / (observation_count + 8)`

The four rates are:
- home attack: goals scored by the home team in its home matches;
- home defence: goals conceded by the home team in its home matches;
- away attack: goals scored by the away team in its away matches;
- away defence: goals conceded by the away team in its away matches.

The match estimates are:

`lambda_home = league_home_avg × (home_attack / league_home_avg) × (away_defence / league_home_avg)`

`lambda_away = league_away_avg × (away_attack / league_away_avg) × (home_defence / league_away_avg)`

`lambda_total = lambda_home + lambda_away`

The team-level display metric is the mean of the team's smoothed home-scoring and away-scoring rates, when each has at least 3 observations. The unified MLS table sorts all current teams by this value, with unavailable values at the bottom.

If the minimum history or sample requirements are not met, the engine returns no estimate. It must not fabricate a value.

## 5. Statistical evaluation

The chronological benchmark uses two-sided Poisson deviance for home and away goals; lower is better. It is not a win-rate, accuracy percentage, or betting return.

Candidate settings are selected on the season immediately before the test season. The active formula is retained as a separate comparator. After the paired-evaluation correction, candidate and active formula are scored on the same eligible fixtures for each comparison.

The active formula is fixed. Calibration does not automatically promote a candidate.

## 6. Not active in the formula

The following are not active formula inputs:
- direct head-to-head adjustment in the active Lambda (a conservative, venue-specific H2H shrinkage is being evaluated only as a shadow candidate);
- player availability/injury adjustments (no verified pre-match availability feed is synchronized);
- ASA xG;
- Elefant match-stats xG;
- referee;
- match events;
- altitude;
- travel distance;
- rest days;
- opponent-strength ratings;
- live match state or bookmaker odds.

Some are available as separate experiments. Their presence in the repository does not mean they are part of the production Lambda calculation.

## 7. Assumptions that still require statistical validation

The following are implementation facts, not proven optimal choices:
1. Window 20 is appropriate for team form.
2. Prior strength 8 is appropriately calibrated.
3. Three samples per team/venue category are sufficient.
4. Thirty league matches are sufficient for the league baseline.
5. A cumulative league average is preferable to a rolling or season-specific baseline.
6. Excluding every same-day result is the right operational cutoff.
7. Regulation-time FT goals are the correct target for the intended MLS Lambda metric.
8. The independent home/away Poisson structure is adequate for the intended use.
9. Historical xG experiments are temporally valid only if the availability of each source value at the historical prediction time can be demonstrated. Current retrieval timestamps alone do not prove historical first availability.

These assumptions belong in statistical validation. They must not be changed merely to improve a retrospective score.

## 8. Change control

A formula change requires:
- a documented hypothesis;
- chronological validation with no future or same-day leakage;
- a paired comparison against the active formula;
- source coverage and provenance checks;
- passing automated tests;
- explicit approval before any production promotion.

This contract describes the code currently in the repository. Any difference between this baseline and the intended product logic must be recorded before changing the active formula.
