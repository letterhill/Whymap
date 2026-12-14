"""Sensitivity experiments E1-E6 for two personas (카공 = studying, 수다 = chatting).

E1 weighting scheme, E2 confirmation threshold, E4 minimum mentions,
E5 handling of unknown attributes, E6 user settings (strength, don't-care,
recent-6-months only, radius). Usage: python experiments.py
"""
import json, os, sys
import pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from whymap_engine import PARAMS, ITEMS, prepare, judge, run, to_table

DATA = os.path.join(os.path.dirname(__file__), "..", "data")
rv = pd.read_csv(os.path.join(DATA, "judgments_v2.csv"), dtype=str)
DIST = json.load(open(os.path.join(DATA, "distances.json")))
STUDY = dict(purpose="카공", must=["콘센트"], prefs=["소음", "좌석 수", "화장실 청결"])
CHAT = dict(purpose="수다", must=[], prefs=["소음", "좌석 편안함", "화장실 청결"])


def top(user, **kw):
    p = dict(PARAMS); p.update(kw)
    res, rk, _ = run(rv, dict(user, radius_km=user.get("radius_km", 1)), p, DIST)
    return res, rk


def show(tag, user, **kw):
    res, rk = top(user, **kw)
    g = pd.Series([x["group"] for x in res.values()]).value_counts().to_dict()
    print(f"{tag:28s} TOP3={rk[:3]} groups={g}")
    return res, rk


for name, u in [("카공", STUDY), ("수다", CHAT)]:
    print("=====", name)
    res, rk = show("default (ROC)", u)
    t = to_table(res, rk); t.to_csv(f"results_{name}.csv", index=False, encoding="utf-8-sig")
    print(t[["cafe_id", "S", "C", "group", "rank"]].sort_values("rank").to_string())
    print("-- E1 weights"); show("50/30/20", u, weights=[.5, .3, .2]); show("rank_sum", u, weights="rank_sum")
    print("-- E2 threshold")
    for th in (.6, .7, .8):
        p = dict(PARAMS); p["threshold"] = th; r = prepare(rv, p)
        v = pd.Series([judge(r[(r.cafe_id == c) & (r.item == it)], p)[0]
                       for c in sorted(rv.cafe_id.unique()) for it in ITEMS])
        print(f"  th={th}: mixed {sum(v == '의견 혼재')} / confirmed {sum(~v.isin(['의견 혼재', '모름']))} "
              f"/ unknown {sum(v == '모름')}  TOP3 {top(u, threshold=th)[1][:3]}")
    print("-- E5 unknown handling"); show("unknown=0", u, unknown=0); show("unknown=0.5", u, unknown=0.5)
    print("-- E4 min mentions"); show("min=2", u, min_reviews=2); show("min=3", u, min_reviews=3); show("min=5", u, min_reviews=5)
    print("-- E6 user settings")
    show("noise: very important", dict(u, strength={"소음": "아주 중요"}))
    show("restroom: don't care", dict(u, dont_care=("화장실 청결",)))
    show("recent 6 months only", dict(u, recent_6m_only=True))
    for km in (2, 3): show(f"radius {km}km", dict(u, radius_km=km))
