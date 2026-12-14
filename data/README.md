# Data

| File | What it is |
|---|---|
| `cafes.csv` | 20 cafes near Ewha / Sinchon (Seoul). `split`: `dev` = C01–C10 (used for tuning), `test` = C11–C20 (held out). `n_reviews` = reviews collected per cafe (813 total). |
| `distances.json` | Distance (m) of each cafe from the search origin near Ewha, used for the 1 / 2 / 3 km radius filter. |
| `judgments_v2.csv` | 443 attribute judgments extracted by Gemini from 381 of the 813 reviews (the others mention none of the six attributes). One row = one review × one attribute. |
| `gold_labels.csv` | 80 cafe-level gold labels (20 cafes × 4 attributes), set by three team members reading the reviews and cross-reviewing to consensus. `모름` = not enough evidence, `의견 혼재` = reviews disagree. |

**Raw review text is not included.** Reviews were copied by hand from public map and blog
pages (Naver, Kakao, Google, blogs) for a class project; the text belongs to its authors and
platforms, so this repository only publishes the derived, text-free judgments. The evidence
quotes and review text columns produced by `extract_reviews.py` were removed for the same reason.

Value vocabulary (Korean, as used by the engine):

| Attribute | Values |
|---|---|
| 콘센트 (power outlets) | 많음 plenty · 부족 few · 없음 none |
| 소음 (noise) | 조용함 quiet · 보통 moderate · 시끄러움 noisy |
| 좌석 수 (seat availability) | 넉넉함 plenty · 보통 · 부족 scarce |
| 좌석 편안함 (seat comfort) | 편함 · 보통 · 불편함 |
| 화장실 청결 (restroom cleanliness) | 깨끗함 · 보통 · 불결 |
| 이용시간 제한 (time limit) | 없음 · 있음 |
