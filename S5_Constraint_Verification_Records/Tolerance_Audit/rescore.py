"""Recompute the DeepSeek 0.6 audit from S2, S3 and S5 with Python 3."""
import csv
from fractions import Fraction as F
from pathlib import Path

root = Path(__file__).resolve().parent
repo = root.parents[1]
levels = [0, 0.5, 1, 2, 5]
labels = [str(p) + '%' for p in levels]
basic = {'length_m', 'width_m', 'floor_height_m', 'floor_count'}
derived = {'height_m', 'gross_floor_area_m2', 'footprint_area_m2', 'aspect_ratio', 'FAR'}


def read(path):
    with path.open(encoding='utf-8-sig', newline='') as fp:
        return list(csv.DictReader(fp))


def save(name, rows):
    with (root / name).open('w', encoding='utf-8-sig', newline='') as fp:
        csv.writer(fp).writerows(rows)


def evaluate(row):
    L, W, h, N, site = [F(row[k] or '0') for k in ('L', 'W', 'h', 'N', 'site')]
    k, op = row['parameter'], row['rule']
    if k not in basic | derived:
        raise ValueError(k)
    values = dict(length_m=L, width_m=W, floor_count=N, floor_height_m=h,
                  height_m=h*N, gross_floor_area_m2=L*W*N,
                  footprint_area_m2=L*W, aspect_ratio=L/W)
    x = L*W*N/site if k == 'FAR' else values[k]
    v, lo, hi = [F(row[j] or '0').limit_denominator(10**6)
                 for j in ('target', 'lower', 'upper')]
    y = {'eq': v, 'lte': min(x, v), 'gte': max(x, v),
         'between': min(max(x, lo), hi)}[op]
    error = 100*(x-y)/abs(y) if x != y else F(0)
    flags = [int(abs(error) > (p if k in derived else 0)) for p in levels]
    return [k, op, float(x), float(y), float(error)], flags


tasks = {r['Task ID']: r for r in read(repo / 'S2_Complete_Test_Task_Dataset/S2_90_Test_Tasks_EN.csv')}
log = read(repo / 'S3_Raw_Experimental_Records/DeepSeek-V4.1-Flash_Temperature_0.6_Experimental_Results_EN.csv')
records = {(r['Task ID'], r['Repeat']): r for r in log}
rows = read(root / 'constraints.csv')
assert len(records) == len(log) == 270 and len(tasks) == 90
runs = {}
violations = [['Task', 'Run', 'Parameter', 'Rule', 'Actual', 'Reference_or_bound',
               'Signed_error_pct'] + labels]
for row in rows:
    key = row['task'], row['run']
    rec = records[key]
    for k, column in zip(('L', 'W', 'h', 'N'),
                         ('Length (m)', 'Width (m)', 'Story Height (m)', 'Number of Stories')):
        if F(row[k]) != F(rec[column]):
            raise ValueError((key, column))
    run = runs.setdefault(key, dict(total=0, cfa=0, failed=[0]*5, cfa_failed=[0]*5))
    info, flags = evaluate(row)
    run['total'] += 1
    if flags[0]:
        violations.append([*key, *info, *flags])
    eligible = row['parameter'] in derived
    run['cfa'] += int(eligible)
    for i, flag in enumerate(flags):
        run['failed'][i] += flag
        if eligible:
            run['cfa_failed'][i] += flag
assert set(runs) == set(records)
for key, run in runs.items():
    rec = records[key]
    run['technical'] = all(rec[k] == v for k, v in (
        ('API Status', 'Success'), ('Parsing Status', 'Format Passed'),
        ('Modeling Status', 'Success'), ('Model Verification', 'Passed'),
        ('Screenshot Status', 'Success')))
    if not run['technical']:
        raise ValueError('This audit requires the fully parsed primary cohort: ' + str(key))


def summary(keys, i):
    n = sum(runs[k]['cfa'] for k in keys)
    bad = sum(runs[k]['cfa_failed'][i] for k in keys)
    failed = sum(bool(runs[k]['failed'][i]) or not runs[k]['technical'] for k in keys)
    return [bad, failed, round(100*(n-bad)/n, 5) if n else 'N/A',
            round(100*(len(keys)-failed)/len(keys), 5), n-bad, n,
            len(keys)-failed, len(keys)]


header = ['Violations', 'Failed_runs', 'CFA_pct', 'SR_pct', 'CFA_satisfied',
          'CFA_total', 'Successful_runs', 'Runs']
overall = [['Tolerance_pct'] + header]
groups = [['Dimension', 'Group', 'Tolerance_pct'] + header]
for i, p in enumerate(levels):
    overall.append([p] + summary(runs, i))
    for field in ('Category', 'Complexity'):
        for value in sorted({t[field] for t in tasks.values()}):
            subset = [k for k in runs if tasks[k[0]][field] == value]
            groups.append([field, value, p] + summary(subset, i))
save('summary.csv', overall)
save('group_summary.csv', groups)
save('strict_violations.csv', violations)
save('run_violation_counts.csv', [['Task', 'Run'] + labels] +
     [[*k, *r['failed']] for k, r in runs.items()])
save('cfa_by_run.csv', [['Task', 'Run', 'All_checks', 'CFA_total'] +
     ['CFA_violations_' + label for label in labels]] +
     [[*k, r['total'], r['cfa'], *r['cfa_failed']] for k, r in runs.items()])
for line in overall:
    print(*line)

# Apply the same S2 rules to each log using its own parsed dimensions.
comparison = [['Log', 'Parsed_runs', 'Tolerance_pct', 'CFA_satisfied', 'CFA_total', 'CFA_pct']]
for path in sorted((repo / 'S3_Raw_Experimental_Records').glob('*_Experimental_Results_EN.csv')):
    data = read(path)
    index = {(r['Task ID'], r['Repeat']): r for r in data}
    assert len(data) == len(index) and set(index) == set(runs)
    eligible = 0
    passed = 0
    for template in rows:
        if template['parameter'] not in derived:
            continue
        rec = index[template['task'], template['run']]
        if rec['Parsing Status'] != 'Format Passed':
            continue
        row = dict(template, L=rec['Length (m)'], W=rec['Width (m)'],
                   h=rec['Story Height (m)'], N=rec['Number of Stories'])
        eligible += 1
        passed += 1 - evaluate(row)[1][levels.index(2)]
    parsed = sum(r['Parsing Status'] == 'Format Passed' for r in data)
    comparison.append([path.name, parsed, 2, passed, eligible,
                       round(100*passed/eligible, 5) if eligible else 'N/A'])
save('cfa_by_condition.csv', comparison)
