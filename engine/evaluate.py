"""Cafe-level agreement between the engine's verdicts and team gold labels.

Gold labels: 20 cafes x 4 attributes = 80 cells, set by three team members
reading the reviews and cross-reviewing to consensus.
C01-C10 = dev (used to choose the prompt rules and the 60% threshold),
C11-C20 = held-out test.

Usage: python evaluate.py
"""
import os, sys
import pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from whymap_engine import PARAMS, prepare, judge

DATA = os.path.join(os.path.dirname(__file__), "..", "data")
ABSTAIN = ("모름", "의견 혼재")   # unknown, mixed


def main():
    rv = pd.read_csv(os.path.join(DATA, "judgments_v2.csv"), dtype=str)
    gold = pd.read_csv(os.path.join(DATA, "gold_labels.csv"))
    r = prepare(rv, dict(PARAMS))
    gold["engine"] = [judge(r[(r.cafe_id == c) & (r.item == it)], PARAMS)[0]
                      for c, it in zip(gold.cafe_id, gold["item"])]
    gold["ok"] = gold.gold == gold.engine
    gold["split"] = ["dev" if int(c[1:]) <= 10 else "test" for c in gold.cafe_id]

    print(f"overall      {gold.ok.sum()}/{len(gold)} ({gold.ok.mean():.0%})")
    for s, d in gold.groupby("split"):
        print(f"{s:12s} {d.ok.sum()}/{len(d)} ({d.ok.mean():.0%})")
    conf = gold[~gold.engine.isin(ABSTAIN)]
    print(f"precision of confirmed verdicts {conf.ok.sum()}/{len(conf)} ({conf.ok.mean():.0%})")
    gu = gold[gold.gold == "모름"]
    print(f"gold=unknown cells where engine invented a value: {(~gu.engine.isin(ABSTAIN)).sum()}/{len(gu)}")
    miss = gold[~gold.ok]
    print(f"errors that are abstentions (engine unknown/mixed): {miss.engine.isin(ABSTAIN).sum()}/{len(miss)}")
    print("\nper attribute:\n", gold.groupby("item").ok.agg(["sum", "count"]).to_string())
    print("\nconfusion (rows = gold, cols = engine):\n", pd.crosstab(gold.gold, gold.engine).to_string())
    gold.to_csv("agreement_detail.csv", index=False, encoding="utf-8-sig")


if __name__ == "__main__":
    main()
