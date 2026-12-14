# WhyMap — Purpose-aware, explainable cafe recommendation from reviews

> *“Why this cafe?”* — WhyMap reads cafe reviews with an LLM, turns them into evidence-backed
> attribute judgments, and ranks cafes for **your** purpose (studying vs. chatting) and priorities,
> while showing **what it doesn’t know** instead of guessing.

Term project · Human–AI Interaction course, Ewha Womans University (Fall 2026) · team project
**Live prototype:** https://claude.ai/artifact/1Kq4vF2paNk7KpJb7SiPoG

<!-- Add a screenshot here: docs/prototype.png -->

---

## Problem

Choosing a cafe to study in means reading dozens of reviews to answer a few concrete questions:
*Is it quiet? Are there outlets? Will I find a seat?* Star ratings don’t answer them, and
LLM summaries can sound confident about things no review actually said.

WhyMap is designed around three human–AI interaction goals:

1. **Explainability** — every recommendation comes with a reason and the review sentence behind it.
2. **Calibrated uncertainty** — when reviews are too few or disagree, the app says *unknown* or
   *mixed* and puts the cafe in a “check before you go” group, rather than inventing an answer.
3. **User control** — users set purpose, must-haves, priority order, importance strength,
   “don’t care”, radius and recency, and choose whether a change applies once or becomes the default.

## How it works

```mermaid
flowchart LR
    A[813 reviews<br/>20 cafes] --> B[LLM extraction<br/>Gemini, 1 review / call]
    B --> C[443 judgments<br/>value + verbatim evidence<br/>+ direct/indirect + condition]
    C --> D[Cafe-level verdict<br/>recency-weighted vote<br/>confirmed / mixed / unknown]
    D --> E[Personalized scoring<br/>ROC weights, S & coverage C]
    E --> F[Groups + ranking<br/>Meets / Check first / Excluded]
    F --> G[Prototype UI<br/>reason + evidence]
```

**1. Extraction** (`extraction/extract_reviews.py`). Each review is sent to Gemini (temperature 0,
JSON output) and mapped to six attributes — outlets, noise, seat availability, seat comfort,
restroom cleanliness, time limit — with a fixed value set. Each judgment must quote its evidence
verbatim, mark it as direct or indirect, and record any applicability condition
(e.g. “on weekdays”, “3rd floor”). Decision rules in the prompt (e.g. “a spacious store” is
*not* evidence of many seats) were derived from errors on the dev cafes only.

**2. Aggregation** (`engine/whymap_engine.py`). Judgments are weighted by recency
(≤ 6 months 1.0, 6–12 months 0.5, older 0.2). An attribute is *unknown* with fewer than 2 mentions,
*confirmed* if one value holds ≥ 60 % of the weighted mentions, and *mixed* otherwise.
Condition-specific judgments are shown in the detail view but kept out of the overall verdict.

**3. Scoring and ranking.** Values are mapped to purpose-specific scores (quiet is ideal for
studying but only moderate for chatting). Priorities become **rank-order-centroid (ROC)** weights
(61 / 28 / 11 % for three items), scaled by importance strength (×2 / ×1 / ×0.5).
The score **S** averages only known attributes; the coverage **C** reports how much of the
user’s weight is actually backed by reviews. A cafe goes to *Check before you go* if a must-have
or the top priority is unknown, or if at most one preference is known; to *Excluded* if a must-have
fails. Within a group, cafes are ranked by S (0.05 bins), then distance.

## Results

**Extraction + aggregation vs. gold labels** (20 cafes × 4 attributes = 80 cells; gold labels
set by three team members by consensus). Prompt rules and the 60 % threshold were chosen on
the dev cafes C01–C10; C11–C20 were held out.

| Metric | Result |
|---|---|
| Agreement, all 80 cells | **64 / 80 (80 %)** |
| Agreement, held-out cafes C11–C20 | **31 / 40 (78 %)** |
| Precision of confirmed verdicts | 39 / 44 (89 %) |
| Gold = *unknown* cells where the engine invented a value | 0 / 22 |
| Errors that are abstentions (engine said unknown/mixed) | 11 / 16 |

Most errors are the engine being *more cautious* than the human labelers, not wrong — the
failure mode we wanted. Noise was the hardest attribute (11 / 20), because reviewers often
qualify quietness by time or floor.

**Sensitivity** (`engine/experiments.py`, study persona). TOP 3 was unchanged across weighting
schemes (ROC, 50/30/20, rank-sum) and radius 1→3 km, but sensitive to evidence thresholds:
raising the minimum mentions from 2 to 5 shrinks the *Meets* group from 8 to 3 cafes, and
“recent 6 months only” leaves 1. This is why those are exposed as user settings rather than hidden.

**Formative pilot study** (n = 5 students, within-subject, counterbalanced; descriptive only)

| Measure | Result |
|---|---|
| Answering 3 questions about a cafe: raw reviews → WhyMap | 110 s → 21 s · correct 2.6 → 3.0 / 3 · confidence 3.6 → 4.0 / 5 |
| Treating *unknown* information as fact (comprehension tasks) | 1 / 15 answers (6.7 %) |
| Explaining why the #1 cafe was recommended | 5 / 5 |
| Condition-editing tasks (apply once / save default / undo) without help | 13 / 15 |
| SUS usability score | mean 93.0 (range 87.5–100) |

With five participants these numbers are indicative only; they guided design changes rather than
proving an effect.

## Repository layout

```
extraction/   LLM extraction script (Gemini, prompt v2)
engine/       scoring engine, evaluation against gold labels, sensitivity experiments
data/         cafes, distances, text-free LLM judgments, gold labels (see data/README.md)
results/      outputs of evaluate.py and experiments.py
prototype/    description of the web prototype (live demo link above)
```

## Reproduce

```bash
pip install -r requirements.txt
cd results
python ../engine/whymap_engine.py ../data/judgments_v2.csv   # golden tests + default ranking
python ../engine/evaluate.py                                  # agreement table above
python ../engine/experiments.py                               # sensitivity experiments
```

Re-running extraction needs your own review CSV and a `GEMINI_API_KEY` environment variable
(never commit keys). Raw reviews are not redistributed; see `data/README.md`.

## My role

This was a team project; I was responsible for the data and system side:

- Coordinated gold labeling of 20 cafes (813 reviews), including two blind re-check rounds.
- Designed and iterated the Gemini extraction pipeline (batching vs. one review per call, evidence and condition fields, dev/test split for prompt rules).
- Implemented the scoring engine, golden tests, evaluation and sensitivity experiments.
- Built the web prototype (from the team’s UI design) and ran the pilot user study.
- Wrote the introduction, evaluation and ethical-issue sections of the final report.

## Limitations

20 cafes and 813 manually collected reviews; one LLM; gold labels by consensus (no
inter-annotator κ); pilot with five participants; schematic map. Review-based recommendation
also inherits review manipulation and popularity bias — small cafes with few reviews get more
*unknowns* and rank lower, which we surface to users rather than hide.

## Acknowledgments

Thanks to my teammates for UI design, labeling and report writing. Parts of the code were
written with the help of an AI coding assistant.

---

### 한국어 요약

WhyMap은 카페 리뷰를 LLM(Gemini)으로 읽어 콘센트·소음·좌석 등 속성을 근거 문장과 함께 추출하고,
사용자의 목적(카공/수다)과 우선순위에 맞춰 카페를 추천하는 **설명 가능한 추천 서비스**입니다.
리뷰가 부족하거나 의견이 갈리면 추측하지 않고 “모름 / 의견 혼재”로 보여 주며,
사용자가 중요도·상관없음·반경·최근 6개월 조건을 직접 조절할 수 있습니다.
이화여대·신촌 카페 20곳, 리뷰 813개로 검증했으며 팀 정답 라벨과 80% 일치(검증용 카페 78%),
5명 대상 예비 사용자 평가에서 SUS 평균 93.0점을 얻었습니다.
