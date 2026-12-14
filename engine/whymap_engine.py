"""WhyMap scoring engine: aggregates per-review LLM judgments into cafe-level
verdicts, scores and ranks cafes for a user's purpose and priorities.

Pipeline: recency weighting -> per-attribute verdict (confirmed / mixed / unknown)
-> purpose-specific value mapping -> ROC-weighted score S and coverage C
-> grouping (meets / needs check / excluded) -> ranking.

Usage:
    python whymap_engine.py ../data/judgments_v2.csv   # runs golden tests, writes results.csv
"""
import sys, datetime as dt
import pandas as pd

ITEMS = ["콘센트", "소음", "좌석 수", "화장실 청결", "이용시간 제한", "좌석 편안함"]
# 중간 보고서 p.46 목적별 변환표 (None = 그 목적에서는 사용 안 함)
SCORES = {
 "콘센트": {"많음": (1, None), "부족": (.5, None), "없음": (0, None)},
 "소음": {"조용함": (1, .5), "보통": (.5, 1), "시끄러움": (0, .3)},
 "이용시간 제한": {"없음": (1, None), "있음": (0, None)},
 "좌석 수": {"넉넉함": (1, None), "보통": (.5, None), "부족": (0, None)},
 "좌석 편안함": {"편함": (None, 1), "보통": (None, .5), "불편함": (None, 0)},
 "화장실 청결": {"깨끗함": (1, 1), "보통": (.5, .5), "불결": (0, 0)},
}
PURPOSE_IDX = {"카공": 0, "수다": 1}

PARAMS = dict(
    weights="ROC",            # "ROC" | [0.5, 0.3, 0.2] | "rank_sum"
    threshold=0.6,            # 판정 확정 비율 (E2: C01~C10에서 60/70/80% 비교 → 60% 선택, 2026-11-26)
    recency=(1.0, 0.5, 0.2),  # ≤6개월 / 6~12개월 / >12개월 (E3)
    no_date_weight=0.5,       # 날짜 없는 블로그 리뷰
    min_reviews=2,            # (E4) MVP: 수동 수집이라 리뷰가 적어 3→2로 낮춤 (2026-11-26 결정)
    unknown="exclude",        # 모름 처리 (E5): "exclude" | 0 | 0.5
    tie=0.05,
    base_date="2026-11-30",
)
STRENGTH = {"아주 중요": 2.0, "중요": 1.0, "조금": 0.5}   # 최종 보고서 9번 ③(2)


def months_between(d0, d1):
    m = (d1.year - d0.year) * 12 + (d1.month - d0.month)
    if d1.day < d0.day: m -= 1          # 엑셀 DATEDIF "m"과 같은 방식 (월 단위)
    return m


def recency_weight(written_at, p):
    if not written_at or pd.isna(written_at): return p["no_date_weight"]
    m = months_between(pd.Timestamp(written_at).date(), pd.Timestamp(p["base_date"]).date())
    return p["recency"][0] if m <= 6 else p["recency"][1] if m <= 12 else p["recency"][2]


def prepare(reviews, p, recent_6m_only=False):
    r = reviews.copy()
    if p.get("exclude_conditional", True) and "condition" in r.columns:
        # 보고서 6번 Task 1-A: 적용조건(요일·시간대·층 등)이 붙은 판정은 카페 종합 판정에 넣지 않고 상세 화면에 따로 표시
        r = r[r["condition"].fillna("").str.strip() == ""]
    r["t"] = [recency_weight(w, p) for w in r["written_at"]]
    if recent_6m_only:
        r = r[r["t"] == p["recency"][0]]   # 6개월 이내 리뷰만 (날짜 없는 리뷰도 빠짐)
    return r


def judge(mentions, p):
    """mentions: DataFrame(llm_value, t) for one cafe×item → (판정, 확정값 비율, 언급 수)"""
    n = len(mentions)
    if n < p["min_reviews"]: return "모름", None, n
    share = mentions.groupby("llm_value")["t"].sum() / mentions["t"].sum()
    top = share.idxmax()
    return (top if share[top] >= p["threshold"] else "의견 혼재"), float(share[top]), n


def item_score(mentions, item, purpose):
    k = PURPOSE_IDX[purpose]
    s = mentions["llm_value"].map(lambda v: SCORES[item][v][k])
    m = mentions[s.notna()]; s = s[s.notna()]
    if m.empty: return None
    return float((m["t"] * s).sum() / m["t"].sum())


def roc(n): return [sum(1 / j for j in range(k, n + 1)) / n for k in range(1, n + 1)]


def weights(prefs, method="ROC", strength=None, dont_care=()):
    prefs = [x for x in prefs if x not in dont_care]
    n = len(prefs)
    if method == "ROC": w = roc(n)
    elif method == "rank_sum": w = [(n - k) / (n * (n + 1) / 2) for k in range(n)]
    else: w = list(method)[:n]
    if strength:
        w = [wi * STRENGTH.get(strength.get(it, "중요"), 1) for wi, it in zip(w, prefs)]
    tot = sum(w)
    return dict(zip(prefs, [wi / tot for wi in w]))


def must_check(verdict, item, purpose):
    if verdict in ("모름", "의견 혼재"): return "확인 필요"
    s = SCORES[item][verdict][PURPOSE_IDX[purpose]]
    return "충족" if s == 1 else "제외" if s == 0 else "확인 필요"


def score(a, w, p):
    """a: {item: a값 or None(모름)}, w: {item: weight} → (S, C, known items)"""
    known = [k for k in w if a.get(k) is not None]
    if p["unknown"] != "exclude":   # E5: 모름을 고정값으로 채워 계산
        a = {k: (a.get(k) if a.get(k) is not None else float(p["unknown"])) for k in w}
        known_for_s = list(w)
    else:
        known_for_s = known
    wk = sum(w[k] for k in known_for_s)
    S = sum(w[k] * a[k] for k in known_for_s) / wk if wk else None
    C = sum(w[k] for k in known) / sum(w.values())
    return S, C, known


def evaluate_cafe(cafe_reviews, user, p):
    purpose = user["purpose"]
    w = weights(user["prefs"], p["weights"], user.get("strength"), user.get("dont_care", ()))
    verdicts, a = {}, {}
    for item in set(w) | set(user.get("must", [])):
        m = cafe_reviews[cafe_reviews["item"] == item]
        v, share, n = judge(m, p)
        verdicts[item] = (v, share, n)
        a[item] = None if v == "모름" else item_score(m, item, purpose)
    musts = {it: must_check(verdicts[it][0], it, purpose) for it in user.get("must", [])}
    S, C, known = score(a, w, p)
    top1 = next(iter(w), None)
    if "제외" in musts.values(): group = "제외"
    elif ("확인 필요" in musts.values() or (top1 and a.get(top1) is None) or len(known) <= 1):
        group = "확인 필요"
    else: group = "충족"
    return dict(verdicts=verdicts, a=a, musts=musts, S=S, C=C, group=group, w=w)


def rank(results, dist=None, radius_km=None, tie=0.05):
    """results: {cafe_id: evaluate_cafe 결과} → 순위 리스트, ask_expand"""
    if not dist: tie = 0   # 거리 정보가 없으면 동점 처리 없이 S 순
    ids = [c for c in results if radius_km is None or dist is None or dist.get(c, 0) <= radius_km * 1000]
    order = {"충족": 0, "확인 필요": 1}
    pool = [c for c in ids if results[c]["group"] in order]
    def key(c):
        S = results[c]["S"] if results[c]["S"] is not None else -1
        return (order[results[c]["group"]], -round(S / tie) if tie else -S, (dist or {}).get(c, 0))
    ranked = sorted(pool, key=key)
    return ranked, len(ranked) < 3


def run(reviews, user, p=PARAMS, dist=None):
    r = prepare(reviews, p, user.get("recent_6m_only", False))
    res = {c: evaluate_cafe(g, user, p) for c, g in r.groupby("cafe_id")}
    for c in reviews["cafe_id"].unique():
        if c not in res: res[c] = evaluate_cafe(r.iloc[0:0], user, p)
    ranked, ask = rank(res, dist, user.get("radius_km"), p["tie"])
    return res, ranked, ask


def to_table(res, ranked):
    rows = []
    for c, x in sorted(res.items()):
        row = {"cafe_id": c, "S": x["S"], "C": x["C"], "group": x["group"],
               "rank": ranked.index(c) + 1 if c in ranked else None}
        for it, (v, share, n) in x["verdicts"].items():
            row[f"{it}_판정"] = v; row[f"{it}_a"] = x["a"].get(it); row[f"{it}_언급"] = n
        rows.append(row)
    return pd.DataFrame(rows)


# ---------- 골든값 확인 (중간 보고서 p.53, 노션 최종본 ROC 값) ----------
def golden_tests():
    p = dict(PARAMS)
    prefs = ["소음", "좌석 수", "화장실 청결"]
    cases = {"A": {"소음": .85, "좌석 수": .60, "화장실 청결": None},
             "B": {"소음": .88, "좌석 수": .80, "화장실 청결": .70},
             "D": {"소음": .95, "좌석 수": .90, "화장실 청결": .90}}
    expect = {"ROC": {"A": (.772, .889), "B": (.838, 1), "D": (.931, 1)},
              (0.5, 0.3, 0.2): {"A": (.756, .80), "B": (.82, 1), "D": (.925, 1)}}
    for method, exp in expect.items():
        w = weights(prefs, method if method == "ROC" else list(method))
        for name, a in cases.items():
            S, C, _ = score(a, w, p)
            assert abs(S - exp[name][0]) < 0.0015 and abs(C - exp[name][1]) < 0.0015, (method, name, S, C)
    w = roc(3); assert [round(x, 3) for x in w] == [0.611, 0.278, 0.111]
    # 판정 규칙: 언급 2개 → 모름, 70% 이상 → 확정, 미만 → 의견 혼재
    m = pd.DataFrame({"llm_value": ["조용함"] * 2, "t": [1, 1]}); assert judge(m, dict(p, min_reviews=3))[0] == "모름"
    p7 = dict(p, threshold=0.7, min_reviews=3)  # 보고서 예시 규칙(70%) 기준 확인
    m = pd.DataFrame({"llm_value": ["조용함"] * 4 + ["시끄러움"], "t": [1] * 5}); assert judge(m, p7)[0] == "조용함"
    m = pd.DataFrame({"llm_value": ["조용함"] * 3 + ["시끄러움"] * 2, "t": [1] * 5}); assert judge(m, p7)[0] == "의견 혼재" and judge(m, p)[0] == "조용함"
    # 필수 조건: 콘센트 없음 → 제외 (C카페)
    assert must_check("없음", "콘센트", "카공") == "제외"
    assert must_check("모름", "이용시간 제한", "카공") == "확인 필요"   # D카페
    # 최신성: 기준일 2026-11-30
    assert recency_weight("2026-07-01", p) == 1.0 and recency_weight("2026-03-01", p) == 0.5 and recency_weight("2025-01-01", p) == 0.2
    print("골든값 테스트 통과: ROC A 0.772/88.9%, B 0.838, D 0.931 · 50/30/20 A 0.756/80%, B 0.82, D 0.925")


DEFAULT_USER = dict(purpose="카공", must=["콘센트"], prefs=["소음", "좌석 수", "화장실 청결"],
                    strength=None, dont_care=(), radius_km=None, recent_6m_only=False)

if __name__ == "__main__":
    golden_tests()
    if len(sys.argv) > 1:
        rv = pd.read_csv(sys.argv[1], dtype=str)
        res, ranked, ask = run(rv, DEFAULT_USER)
        t = to_table(res, ranked); t.to_csv("results.csv", index=False, encoding="utf-8-sig")
        print("TOP 3:", ranked[:3], "/ 반경 확장 질문 필요:", ask)
