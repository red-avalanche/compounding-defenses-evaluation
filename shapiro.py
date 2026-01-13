from scipy import stats
import numpy as np
import json

def per_diff(a, b):
    diff = a - b
    psum = a + b
    denom = psum / 2
    ratio = diff / denom
    return ratio * 100

DEBUG = False

with open("16k_clean_results.json", mode="rb") as conf:
    results_file = json.load(conf)

base_candidates = {}
test_candidates = {}
modmaps = [
    "[0, 0, 0, 0, 0, 0]",
    "[0, 0, 0, 0, 0, 1]",
    "[0, 0, 0, 0, 1, 0]",
    "[0, 0, 0, 1, 0, 0]",
    "[0, 0, 0, 1, 0, 1]",
    "[0, 0, 0, 1, 1, 0]",
    "[0, 0, 1, 0, 0, 0]",
    "[0, 0, 1, 0, 0, 1]",
    "[0, 0, 1, 0, 1, 0]",
    "[1, 0, 0, 0, 0, 0]",
    "[1, 0, 0, 0, 0, 1]",
    "[1, 0, 0, 0, 1, 0]",
    "[1, 0, 0, 1, 0, 0]",
    "[1, 0, 0, 1, 0, 1]",
    "[1, 0, 0, 1, 1, 0]",
    "[1, 0, 1, 0, 0, 0]",
    "[1, 0, 1, 0, 0, 1]",
    "[1, 0, 1, 0, 1, 0]",
    "[1, 1, 0, 0, 0, 0]",
    "[1, 1, 0, 0, 0, 1]",
    "[1, 1, 0, 0, 1, 0]",
    "[1, 1, 0, 1, 0, 0]",
    "[1, 1, 0, 1, 0, 1]",
    "[1, 1, 0, 1, 1, 0]",
    "[1, 1, 1, 0, 0, 0]",
    "[1, 1, 1, 0, 0, 1]",
    "[1, 1, 1, 0, 1, 0]",
] 

tests = ["binarytrees","fannkuchredux","fasta","knucleotide","mandelbrot","nbody","pidigits","regexredux","spectralnorm" ]
"""
pvalues = dict([
        (0.99,0.986)
        (0.98,0.983),
        (0.95,0.978),
        (0.9,0.972),
        (0.5,0.938),
        (0.1,0.869),
        (0.05,0.842),
        (0.02,0.806),
        (0.01,0.781),
    ])
"""

for mod in modmaps:
    for test in results_file['results']:
        if test.get('times', None) and str(test['mod_map']) == mod:
            key = f"{mod} {test['compilation'].split(' ',1)[0]} {test['benchmark_candidate']}"
            if mod == modmaps[0]:
                base_candidates[key] = test['times']
            else:
                test_candidates[key] = test['times']
            if DEBUG: print(f"Added {key} with {test['times']}")

normal = 0
not_normal = 0
for k,v in dict(**base_candidates, **test_candidates).items():
    normal_results = stats.shapiro(
        x=v,
        nan_policy="raise",
    )
    if normal_results.pvalue < 0.01:
        if DEBUG: print(f"{k} not normally distributed: {normal_results.pvalue}")
        not_normal += 1
    else:
        normal += 1

print(f"Normal: {normal}")
print(f"Not Normal: {not_normal}")

diff = 0
no_diff = 0
mod_count = {m:0 for m in modmaps}
for test_task in tests:
    type_lists = []
    for entry in results_file['results']:
        """
        if not entry.get('times',None):
            print(f"Key 'times' does not exist for {entry['benchmark_candidate']} {entry['mod_map']}")
            print(f"Keys {list(entry.keys())}")
            continue
        """
        if entry.get('times', None) and test_task in entry['benchmark_candidate']:
            type_lists.append(entry['times'])
    print(f"Checking variance for {len(type_lists)} entries of {test_task}")
    variance = stats.levene(*type_lists, nan_policy='raise').pvalue         
    if variance < 0.05:
        print(f"{test_task} tests do not have equal variance: {variance}")
    else:
        print(f"{test_task} does have equal variance")

    test_count = {m:0 for m in modmaps}
    test_change = {m:[] for m in modmaps}
    for cand,times in base_candidates.items():
        for tcand, ttimes in test_candidates.items():
            if test_task in cand and test_task in tcand and 'go' not in cand and 'rust' not in cand:
                sigdiff = stats.mannwhitneyu(x=times, y=ttimes, nan_policy='raise')
                if sigdiff.pvalue < 0.05:
                    mod_count[" ".join(tcand.split(' ')[:6])] += 1
                    test_count[" ".join(tcand.split(' ')[:6])] += 1
                    test_change[" ".join(tcand.split(' ')[:6])].append(per_diff(np.median(ttimes).item(), np.median(times).item()))
                    diff += 1
                    if DEBUG: print(f"Difference detected between {cand} and {tcand}: {sigdiff.pvalue}")
                else:
                    no_diff += 1
    print(f"{test_task} Count:")
 #   for k,v in test_count.items():
 #       print(f"{k}: {v}")
 #   print(f"{test_task} Change:")
 #   for k,v in test_change.items():
 #       print(f"{k}: {np.average(v).item()}")

print(f"Difference: {diff}")
print(f"No Difference: {no_diff}")
print(f"Mod Spread:")
#for k,v in mod_count.items():
#    print(f"{k}: {v}")
