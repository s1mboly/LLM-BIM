Constraint fidelity and run success

Run python3 rescore.py in this folder with the S2 and S3 folders in their original locations. Python 3 uses only its standard library. The script checks the recorded dimensions and story counts against the 270 DeepSeek-V4.1-Flash runs at temperature 0.6. All runs passed technical checks. Only cfa_by_condition.csv extends the analysis to all five logs.

Equation (2) pools satisfied relational and derived constraint instances over all eligible instances. Each eligible row in constraints.csv contributes once. Footprint, gross floor area, total height, length-to-width ratio and simplified FAR contribute 333 instances. The other 708 checks on length, width, story height and story count are excluded from CFA, including bounds. They remain in the run success test. The 708 checks are not a PA denominator. A group with zero eligible instances has no CFA.

At the 2% baseline, 299/333 constraints and 237/270 runs pass. Each successful run requires technical success and no quantitative violations. The relative tolerance applies only to derived or relational values. For inequalities, measure relative error against the breached bound. Values exactly at the tolerance pass. Basic parameters must satisfy their exact value or bound. Calculations use rational arithmetic with target denominators capped at one million. Units are metres and square metres.

T013 correction
S2 specifies length 25 m, width 24 m, story height 4 m and at most 10 stories. All three runs satisfy those conditions. The earlier audit included extra footprint, gross area and total height checks. Removing those nine passing instances changes baseline CFA from 308/342 to 299/333, category N from 101/102 to 92/93 and L1 from 56/57 to 47/48. Run outcomes are unchanged.

Generated files
summary.csv reports pooled counts, CFA and SR at each tolerance. Violations counts only CFA-eligible violations.
group_summary.csv uses the same calculation within each category and complexity level. Each dimension partitions the cohort separately.
cfa_by_run.csv gives the total check count, CFA denominator and CFA violation counts for each run. A zero denominator contributes nothing to pooled CFA.
run_violation_counts.csv counts all quantitative violations per run, including basic parameters.
strict_violations.csv lists checks that fail at zero tolerance, with 1 for violated and 0 for satisfied at each threshold.
cfa_by_condition.csv reports baseline CFA across all five S3 logs. Only parsed outputs contribute. Two unparsed GPT runs on T086 exclude six derived instances. The T071 height limit is 48 m as specified in S2, correcting the earlier 44 m entry. This correction leaves the primary results unchanged.
