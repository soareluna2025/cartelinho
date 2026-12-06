# MLS Lambda v0.1 — calculation contract

**State:** experimental baseline; not a promoted or final formula.  
**Competition scope:** MLS only.  
**Input:** completed `FT` matches from `fixtures_history`, seasons 2018–2026.  
**Excluded:** xG, other competitions, AlohaScan prediction outputs, upcoming fixtures.

## Match-time calculation

For a historical MLS match at time (t), the engine first builds the league baselines from earlier matches only:

- `mu_home(t)`: average home goals in MLS matches before (t).
- `mu_away(t)`: average away goals in MLS matches before (t).

The first 30 historical matches are warm-up only. No guessed baseline is inserted.

For each team, the engine keeps the most recent (W) matches in the relevant venue role. The default candidate has (W=20). Each rate is smoothed toward the relevant league baseline using a prior weight (k=8):

[
R = \frac{G + k\mu}{n+k}
]

where (G) is the goals total in that team's retained sample and (n) is the sample size.

The values are:

[
Attack_{home} = \frac{HomeGoalsForRate}{\mu_{home}}
]

[
Defence_{away} = \frac{AwayGoalsConcededRate}{\mu_{home}}
]

[
\lambda_{home} = \mu_{home} \times Attack_{home} \times Defence_{away}
]

[
\lambda_{away} = \mu_{away} \times Attack_{away} \times Defence_{home}
]

[
\lambda_{total} = \lambda_{home} + \lambda_{away}
]

The engine emits a value only when each of the four team/venue samples contains at least three earlier matches. All matches on the same calendar date are calculated against the same prior-day history because reliable kickoff ordering is not guaranteed. Scores from that date are added only after the entire date batch is calculated. Therefore neither the match's own score, another same-day result, nor any future result can influence its Lambda.

## Daily learning experiment

Three fixed rolling windows are compared: 10, 20 and 30 matches; the prior weight remains 8 in this first experiment.

The latest 20% of unique MLS calendar dates is reserved as a chronological holdout. For each candidate, historical Lambda values are calculated using only earlier dates, then the candidate's MAE and signed bias are measured on the holdout. At least 10 evaluated holdout matches are required before a candidate can be selected.

The lowest-holdout-MAE candidate is automatically selected for that calculation run and for the next daily recalculation. The choice is recalculated from the full MLS history every day; it is not a permanent formula release or a claim of independent validation. No betting or upcoming-match output is generated.

## Important limitations

- The baseline is intentionally simple and is only the first measurable implementation.
- No xG, player, injury, lineup, weather or tactical feature is used yet.
- Exact team-name identity is used; aliases and relocations need a reviewed canonical mapping before they can be merged.
- The diagnostic MAE is computed over the chronological history used for candidate comparison; it must not be presented as out-of-sample performance.
- This engine produces historical Lambda calculations only. It does not expose upcoming-match forecasts, tips, odds or selections.
