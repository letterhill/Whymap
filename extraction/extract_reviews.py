"""WhyMap review attribute extraction (prompt v2).

Sends each review to Gemini, one review per call, and keeps only answers whose
item/value are in the allowed vocabulary. Every judgment carries a verbatim
evidence quote, a direct/indirect tag and an applicability condition
(time of day, floor, ...). Progress is saved per review so a stopped run resumes.

Usage:
    pip install google-genai pandas
    export GEMINI_API_KEY=...          # never commit your key
    python extract_reviews.py reviews_input.csv judgments_v2.csv

Input CSV columns: cafe_id, review_id, written_at, source, text
"""
import json, os, sys, time, threading
import pandas as pd
from concurrent.futures import ThreadPoolExecutor
from google import genai
from google.genai import types

MODEL = "gemini-3.8-flash"
PROMPT_VERSION = "v2-report"   # decision rules were derived from errors on the dev cafes C01-C10 only
WORKERS = 8                    # lower to 4 if you hit 429 rate limits
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

ITEMS = {
 "콘센트": ["많음", "부족", "없음"],
 "소음": ["조용함", "보통", "시끄러움"],
 "이용시간 제한": ["없음", "있음"],
 "좌석 수": ["넉넉함", "보통", "부족"],
 "좌석 편안함": ["편함", "보통", "불편함"],
 "화장실 청결": ["깨끗함", "보통", "불결"],
}
PROMPT = """너는 카페 리뷰에서 정보를 뽑는 도우미야.
아래 리뷰에서 다음 항목에 대한 정보만 찾아.
항목과 가능한 값:
- 콘센트: 많음 / 부족 / 없음
- 소음: 조용함 / 보통 / 시끄러움
- 이용시간 제한: 없음 / 있음
- 좌석 수: 넉넉함 / 보통 / 부족
- 좌석 편안함: 편함 / 보통 / 불편함
- 화장실 청결: 깨끗함 / 보통 / 불결

규칙:
1. 리뷰에 근거가 있는 항목만 답해. 추측하지 마.
2. "근거"에는 리뷰 원문을 한 글자도 바꾸지 말고 그대로 옮겨.
3. 직접 말한 경우 "직접", 돌려 말한 경우 "간접"으로 표시해.
   (예: "충전하면서 오래 있었어요" → 콘센트 판정하지 않음 — 사용 경험만 확인, 수량 미확인)
4. 한 문장에 여러 항목이 있으면 각각 따로 답해.
5. 해당 항목이 없으면 빈 목록 []을 답해.
6. 아래 형식의 JSON만 답해.
7. 리뷰에서 확인할 수 있는 사실보다 강한 표현으로 판정하지 마.
   수량, 정책, 항상성은 명시적인 근거가 없으면 추측하지 마.
8. 요일·시간대·층 등 조건이 붙은 표현은 "적용조건"에 그 조건을
   함께 적어. 조건이 없으면 빈 값으로 둬.

판정 기준:
- 콘센트: "자리마다 있다", "콘센트 많다"처럼 양을 말할 때만 많음. 양 없이 "콘센트 있다", "일부 자리만 있다", "콘센트 자리 경쟁" = 부족.
- 소음: "조용하다"를 분명히 말할 때만 조용함. "적당히 조용", "대화 소리 정도", "시끄럽지 않다" = 보통.
- 좌석 수: 매장이 "넓다", "층고가 높다"는 공간 얘기라 좌석 수로 판정하지 마. "자리가 많다", "자리 여유 있다" = 넉넉함. "만석", "자리 없다", "웨이팅", "사람이 꽉 찼다", "좁다" = 부족.

[{"항목": "", "값": "", "근거": "", "근거유형": "직접|간접", "적용조건": ""}]

리뷰: """

LOCK = threading.Lock()
DONE = set()
PROGRESS = None

def call(row):
    for attempt in range(6):
        try:
            res = client.models.generate_content(
                model=MODEL, contents=PROMPT + row.text,
                config=types.GenerateContentConfig(temperature=0, response_mime_type="application/json"))
            out = json.loads(res.text)
            if isinstance(out, dict): out = next((v for v in out.values() if isinstance(v, list)), [out])
            return out, ""
        except Exception as e:
            msg = str(e)
            if "404" in msg or "API key" in msg: raise
            if "PerDay" in msg: return None, "daily_quota"
            time.sleep(5 * (attempt + 1))
    return None, "failed"

def work(row):
    out, err = call(row)
    rec = {"review_id": row.review_id, "error": err, "items": []}
    for o in (out or []):
        if not isinstance(o, dict): continue
        it, v, ev = o.get("항목"), o.get("값"), (o.get("근거") or "")
        if it in ITEMS and v in ITEMS[it]:
            rec["items"].append({"item": it, "value": v, "evidence": ev,
                                 "evidence_in_text": bool(ev) and ev in row.text,   # verbatim-evidence check
                                 "evidence_type": o.get("근거유형", ""), "condition": o.get("적용조건", "")})
    if err: return err
    with LOCK:
        with open(PROGRESS, "a", encoding="utf-8") as f: f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        DONE.add(row.review_id)
    return ""


if __name__ == "__main__":
    in_path, out_path = sys.argv[1], sys.argv[2]
    PROGRESS = out_path + ".progress.jsonl"
    df = pd.read_csv(in_path, dtype=str).fillna("")
    if os.path.exists(PROGRESS):
        for line in open(PROGRESS, encoding="utf-8"):
            DONE.add(json.loads(line)["review_id"])
    todo = df[~df.review_id.isin(DONE)]
    print("done", len(DONE), "/ remaining", len(todo), flush=True)
    with ThreadPoolExecutor(WORKERS) as ex:
        errs = list(ex.map(work, todo.itertuples()))
    print("failed this run:", sum(1 for e in errs if e), "/ daily quota:", sum(1 for e in errs if e == "daily_quota"))

    rows = []
    for line in open(PROGRESS, encoding="utf-8"):
        rec = json.loads(line)
        for it in rec["items"]:
            rows.append({"review_id": rec["review_id"], **it})
    out = pd.DataFrame(rows).merge(df, on="review_id", how="left")
    out = out[["cafe_id", "review_id", "written_at", "source", "text", "item", "value", "evidence",
               "evidence_in_text", "evidence_type", "condition"]].rename(columns={"value": "llm_value"})
    out["model"] = MODEL; out["prompt"] = PROMPT_VERSION
    out.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(len(DONE), "/", len(df), "reviews,", len(out), "judgments; evidence not found verbatim:",
          int((~out.evidence_in_text).sum()))
