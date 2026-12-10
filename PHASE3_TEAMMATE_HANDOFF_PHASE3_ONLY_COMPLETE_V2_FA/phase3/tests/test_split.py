import itertools
import unittest
from collections import Counter, defaultdict
from datetime import datetime, timezone
from fractions import Fraction

import numpy as np
import pandas as pd

from phase3.contracts import CATS, DATES, KEY, STAGES
from phase3.split import assign, optimize


def ms(month, day=1):
    return int(datetime(2020, month, day, tzinfo=timezone.utc).timestamp()*1000)


def brute(rows):
    groups = defaultdict(list)
    totals = Counter()
    for c, p, a, z in rows.itertuples(index=False, name=None):
        groups[p].append((c, a, z))
        totals[c] += 1
    months = [ms(i) for i in range(1, 13) if rows.t5_utc_ms.min() <= ms(i) <= rows.t15_utc_ms.max()]
    candidates = []
    for b1, b2 in itertools.combinations(months, 2):
        assigned = {}
        counts = Counter()
        for p, members in groups.items():
            stages = set()
            for c, a, z in members:
                if z < b1:
                    stages.add("train")
                elif b1 <= a and z < b2:
                    stages.add("validation")
                elif b2 <= a:
                    stages.add("test")
                else:
                    stages.add("excluded")
            stage = stages.pop() if len(stages)==1 else "excluded"
            for c, _, _ in members:
                assigned[c, p] = stage
                counts[c, stage] += 1
        if not all(counts[c,s] for c in CATS for s in STAGES):
            continue
        obj = sum(abs(Fraction(counts[c,s], totals[c])-target)
                  for c in CATS for s,target in zip(STAGES, map(Fraction, (".7",".15",".15"))))/4
        kept = sum(counts[c,s] for c in CATS for s in STAGES)
        candidates.append((obj,-kept,b1,b2,assigned))
    return sorted(candidates)


def cohort(seed, mirror=False):
    rng = np.random.default_rng(seed)
    rows = []
    timeline = [(1,1), (6,6), (11,11)]
    timeline += [(int(a), int(min(11,a+rng.integers(0,4)))) for a in rng.integers(1,11,25)]
    for ci, c in enumerate(CATS):
        for i, (start, end) in enumerate(timeline):
            if not mirror and i>3 and i!=7 and rng.integers(0,4)==0:
                continue
            parent = f"shared_{i}" if i%7==0 else f"{ci}_{i}"
            if i==7 and ci==1 and not mirror:
                start, end = 1, 11
            rows.append((c,parent,ms(start),ms(end,2)))
    return pd.DataFrame(rows, columns=KEY+DATES)


class SplitTest(unittest.TestCase):
    def test_exact_oracle_unequal_categories_and_crossing_parents(self):
        for seed in range(7):
            with self.subTest(seed=seed):
                data = cohort(seed)
                options = brute(data)
                assignments, info = optimize(data.sample(frac=1, random_state=seed), ms(12))
                score, kept, b1, b2, stages = options[0]
                self.assertEqual(Fraction(*info["exact_score"]), score)
                self.assertEqual(info["feasible_pairs"], len(options))
                self.assertEqual(info["bounds_ms"], [b1,b2])
                self.assertEqual(assignments.split.to_dict(), stages)
                self.assertEqual(sum(assignments.split != "excluded"), -kept)
                self.assertEqual(info["overlap_parents"], 0)
                shared = assignments.xs("shared_7",level="parent_asin")
                self.assertTrue((shared.split == "excluded").all())
                self.assertTrue((assignments.xs("shared_0",level="parent_asin").split == "train").all())
                self.assertEqual(sum(x["eligible"] for x in info["categories"].values()), len(data))

    def test_equal_boundary_and_crossings(self):
        self.assertEqual(list(assign(np.array([1,1,3,3,5,4,1]),np.array([2,3,4,5,6,6,6]),3,5)),
                         ["train","excluded","validation","excluded","test","excluded","excluded"])

    def test_empty_infeasible_and_unknown_maturity(self):
        data = cohort(1)
        for frame,end in [(data.assign(t15_utc_ms=ms(12)),ms(12)), (data,ms(8)), (data,None),
                          (data[data.category!=CATS[-1]],ms(12)), (data,ms(1))]:
            with self.assertRaises(ValueError):
                optimize(frame,end)

    def test_exact_tie_more_rows_then_calendar_order(self):
        rng = np.random.default_rng(3)
        starts = np.r_[1,6,11,rng.integers(1,11,17)]
        ends = np.r_[1,6,11,np.minimum(11, starts[3:]+rng.integers(0,4,17))]
        rows = [(c, f"p{i}", ms(a), ms(z,2)) for c in CATS for i,(a,z) in enumerate(zip(starts,ends))]
        data = pd.DataFrame(rows, columns=KEY+DATES)
        options = brute(data)
        ties = [x for x in options if x[0]==options[0][0]]
        self.assertGreater(len({x[1] for x in ties}),1)
        _, info = optimize(data, ms(12))
        self.assertEqual(info["bounds_ms"], list(options[0][2:4]))
        few = data[data.parent_asin.isin(["p0","p1","p2"])]
        candidates = brute(few)
        self.assertGreater(len(candidates),1)
        self.assertEqual(optimize(few,ms(12))[1]["bounds_ms"], list(candidates[0][2:4]))

    def test_no_targets_or_content_in_split(self):
        data = cohort(2)
        for col in ("future_low_share","text_document","split","model_score"):
            with self.assertRaises(ValueError):
                optimize(data.assign(**{col:0}),ms(12))

    def test_parent_in_two_valid_periods_excluded_as_group(self):
        base = cohort(4,True)
        rows = [(CATS[0],"opposite",ms(1),ms(1,2)), (CATS[1],"opposite",ms(11),ms(11,2))]
        data = pd.concat([base,pd.DataFrame(rows,columns=KEY+DATES)],ignore_index=True)
        assignment,info = optimize(data,ms(12))
        pair = assignment.xs("opposite",level="parent_asin")
        self.assertEqual(pair.cause.tolist(),["members_in_different_periods"]*2)
        self.assertTrue((pair.split=="excluded").all())
        self.assertEqual(sum(p["rows"] for p in info["parts"].values()),len(data))
