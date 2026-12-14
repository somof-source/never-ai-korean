#!/usr/bin/env python3
"""AI 티 검사기: 한국어 글에서 AI 티가 나는 자리를 찾아 줄 번호와 함께 보여 준다.

쓰는 법
  python3 check.py 글.md
  python3 check.py 글1.md 글2.txt
  cat 글.txt | python3 check.py
  python3 check.py 글.md --json      # 결과를 JSON 으로

고치지는 않는다. 걸린 것은 「고칠 후보」이고, 고칠지는 SKILL.md 의 기준으로 정한다.
파이썬 3.8+ 표준 라이브러리만 쓴다.
"""
import json
import re
import sys
import unicodedata

# ── 1. 낱말 ──────────────────────────────────────────────
AI_WORDS = [
    (r"세우|세울|세운|세워|세웁", "세우다 · 내세우다 · 앞세우다 → 정하다 · 강조하다 · 먼저 보여 주다"),
    (r"걸음", "걸음 → 단계 · 과정"),
    (r"가르(?!치)(?:는|다|고|며|기|면|던)|갈라(?:서|야|지)", "가르다 → 나누다 · 결정하다"),
    (r"견[주줄준줘]", "견주다 → 비교하다"),
    (r"(?:^|[\s(])축(?:을|이|으로|에서|에|의|과|도|은)?(?=[\s.,)]|$)", "축 → 기준 · 쪽 · 면"),
    (r"(?:^|[\s(])칸(?:을|이|에|의|으로|은|도|만|마다)?(?=[\s.,)]|$)", "칸 → 단계 · 상품 · 옵션"),
    (r"짚(?:어|고|는|다|을|으|었)", "짚다 → 말하다 · 찾다 · 살펴보다"),
    (r"같은 결|결로|결이 ", "결 → 분위기 · 톤"),
    (r"엮(?:어|은|는|다|었)", "엮다 → 묶다 · 만들다"),
    (r"데우|데워", "데우다 → (업계 말로) 관심을 높이다"),
    (r"도는 길", "도는 길 → 과정 · 사이클"),
    (r"추렸|추려(?:서|야|낸)", "추리다 → 고르다 · 만들다"),
]
PUFFED = [
    (r"인사이트", "인사이트 → 알게 된 것"),
    (r"핵심(?:적|은|이|을|의)?", "핵심 → 가장 중요한 · 먼저 볼"),
    (r"최적화", "최적화 → 무엇을 어떻게 맞추는지 구체적으로"),
    (r"혁신적|획기적", "혁신적 · 획기적 → 무엇이 새로운지 구체적으로"),
    (r"다양한", "다양한 → 몇 가지인지 · 무엇인지"),
    (r"시너지", "시너지 → 함께 내는 효과"),
    (r"여정", "여정 → 과정"),
    (r"자리매김", "자리매김 → 자리 잡다"),
    (r"원활한|원활하", "원활한 → 막힘없는 · 빠른"),
    (r"극대화", "극대화 → 늘리다 · 키우다"),
]
SOURCE_NARRATION = [
    (r"에 따르면|자료(?:에|에서|를 보면)|기록(?:을|으로) 보면|회의록(?:에서|에는)|일지(?:에서|에는|에)|원온원(?:에서|은)", "자료를 옮겨 적는 말"),
    (r"(?:정리|기록|요약)했습니다|적었습니다|적혀 있습니다|라는 말이 나왔습니다|라고 (?:적었|불렀)습니다", "누가 무엇을 적었다고 옮김"),
    (r"(?:가장 )?자주 나오는 (?:말|단어)", "자료를 세어 본 티"),
]
FORMULA = [
    (r"결국 .{0,30}(?:이어집니다|이어진다|직결됩니다)|하는 이유(?:입니다|다)\.?$|핵심은 .{0,30}(?:입니다|다)|중요한 것은 .{0,30}(?:입니다|이다)", "결산 공식(결국 ~로 이어집니다 · ~하는 이유입니다 · 핵심은 ~)"),
    (r"살펴보겠습니다|알아보겠습니다|알아봅시다|살펴봅시다|이야기해 보겠습니다", "예고 문장"),
    (r"\d{1,2} ?장(?:에서|에서는|에서도|의 내용|으로 돌아가) ?(?:본|말한|다룬|살펴본|나온|이야기한|설명한|봤|말했|다뤘)|\(\d{1,2} ?장[^()]{0,6}\)|(?:앞|뒤|다음|이전|지난) 장에서|(?:^|[^\d])0\d ?장(?:에서|의|으로)", "장 번호로 가리킴 → 개념 이름으로(「포지셔닝에서 본 것처럼」)"),
    (r"^(?:또한|이처럼|따라서|이를 통해|이와 같이|결론적으로|요컨대),?\s", "문두 연결어"),
]

# 숫자로 묶어 강조(「다섯 가지 핵심」 「세 걸음」 「두 축」): 제목에 있으면 바로, 본문은 세 번 넘게 나오면
NUM_FRAME = re.compile(r"(?:(?<![가-힣])(?:한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)|(?<!\d)\d{1,2})\s?(?:가지(?!고|다|신|셨|런|는 )|걸음|축(?!하|제|구|복|소|적)|기둥|요소|원칙|비결|법칙|단계(?!적))")
# 주어와 겉도는 만능 술어(「온도는 ~를 말합니다」)
GENERIC_PRED = re.compile(r"[가-힣A-Za-z]+(?:은|는) [^.?!]{4,60}?(?:을|를) (?:말합니다|뜻합니다|의미합니다|가리킵니다|말한다|뜻한다|의미한다)")
# 사람은 안 쓰는 말(「이 방향으로 씁니다」)
VAGUE = re.compile(r"(?:이|그|같은) (?:방향|흐름|결)(?:으로|대로|로)")

EN_PAREN = re.compile(r"\((?:[A-Za-z][A-Za-z .,&'\-/]{2,})\)")
CITE_PAREN = re.compile(r"\([^()]{0,80}?(?:19|20)\d\d[^()]{0,30}\)")
heading_lines = {}
DASH = re.compile("[\u2014\u2013]")  # 엠 대시 · 엔 대시
EMOJI = re.compile("[\U0001F300-\U0001FAFF\U00002700-\U000027BF\U0001F000-\U0001F2FF\u2600-\u26FF]")


def clean_lines(text):
    """코드 블록 · HTML 태그 · 마크다운 머리 기호를 걷고 (줄 번호, 글) 목록을 돌려준다."""
    out, in_code = [], False
    for i, raw in enumerate(text.splitlines(), 1):
        s = raw.rstrip()
        if s.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        s = re.sub(r"<[^>]+>", " ", s)
        s = re.sub(r"^\s{0,3}(?:#{1,6}\s+|[-*+]\s+|\d+[.)]\s+|>\s?)", "", s)
        s = s.replace("**", "").replace("__", "").strip()
        if s:
            out.append((i, s))
    return out


def sentences(lines):
    """(줄 번호, 문장) 목록. 표의 줄(|로 시작)은 문장 셈에서 뺀다."""
    out = []
    for n, s in lines:
        if s.startswith("|"):
            continue
        for part in re.split(r"(?<=[.!?…])\s+", s):
            p = part.strip()
            if len(p) >= 2:
                out.append((n, p))
    return out


def ending(sent):
    t = re.sub(r"[\s\"'”’」』)\]]+$", "", sent)
    t = re.sub(r"[.!?…~]+$", "", t)
    if t.endswith("니다") or t.endswith("니까"):
        return "니다"
    if re.search(r"(?:까요|나요|가요|ㄹ까|을까|을까요|할까요)$", t) or sent.rstrip().endswith("?"):
        return "물음"
    if t.endswith("죠") or t.endswith("지요"):
        return "죠"
    if t.endswith("세요"):
        return "권유"
    if t.endswith("요"):
        return "요"
    if re.search(r"(?:겁니다|거예요|거죠|셈이니까요)$", t):
        return "까닭"
    if t.endswith("다"):
        return "다"
    return "기타"


def around(line, masked, pos):
    """걸린 자리가 든 문장만 보여 준다(줄이 길 때)."""
    starts = [0] + [m.end() for m in re.finditer(r"[.!?…]\s+", masked)]
    st = max(x for x in starts if x <= pos)
    nxt = [x for x in starts if x > pos]
    return line[st:(nxt[0] if nxt else len(line))].strip()


def hangul_len(s):
    return sum(1 for ch in s if not ch.isspace())


def check(text):
    global heading_lines
    heading_lines = {i: True for i, raw in enumerate(text.splitlines(), 1) if re.match(r"^\s{0,3}#{1,6}\s", raw)}
    lines = clean_lines(text)
    sents = sentences(lines)
    report = {"sentences": len(sents), "chars": sum(hangul_len(s) for _, s in lines), "findings": []}

    def add(kind, line, msg, snippet):
        report["findings"].append({"kind": kind, "line": line, "msg": msg, "snippet": snippet[:90]})

    # 1. 어미
    ends = [ending(s) for _, s in sents]
    counts = {}
    for e in ends:
        counts[e] = counts.get(e, 0) + 1
    report["endings"] = counts
    nida = counts.get("니다", 0)
    report["nida_ratio"] = round(nida / len(ends), 2) if ends else 0
    run, best, best_at = 0, 0, None
    for (n, s), e in zip(sents, ends):
        run = run + 1 if e == "니다" else 0
        if run > best:
            best, best_at = run, n
        if run == 5:
            add("어미", n, "「~니다」가 다섯 번 넘게 이어져요: 하나를 「~일 수도 있습니다 · ~하지 마세요 · ~죠 · ~했던 겁니다」로", s)
    report["nida_longest_run"] = best

    # 2. 짧은 문장 연타
    run = []
    for n, s in sents:
        if hangul_len(s) < 22:
            run.append((n, s))
        else:
            if len(run) >= 3:
                add("짧은 문장", run[0][0], f"짧은 문장 {len(run)}개가 연달아 나와요: 이어지는 생각은 한 문장으로", " / ".join(x for _, x in run))
            run = []
    if len(run) >= 3:
        add("짧은 문장", run[0][0], f"짧은 문장 {len(run)}개가 연달아 나와요: 이어지는 생각은 한 문장으로", " / ".join(x for _, x in run))

    # 3. 낱말 · 자료 옮기기 · 공식 · 숫자 묶음 · 술어
    num_hits = []
    for n, s in lines:
        quoted = re.sub(r"[“\"「『‘'][^”\"」』’']{0,300}[”\"」』’']", " ", s)  # 따옴표 안(남의 말)은 빼요
        for group, kind in ((AI_WORDS, "AI 낱말"), (PUFFED, "부풀린 말"), (SOURCE_NARRATION, "자료 옮기기"), (FORMULA, "공식 · 예고")):
            for pat, msg in group:
                m = re.search(pat, quoted)
                if m:
                    add(kind, n, msg, around(s, quoted, m.start()))
        for m in NUM_FRAME.finditer(quoted):
            num_hits.append((n, m.group(0), around(s, quoted, m.start()), heading_lines.get(n, False)))
        m = GENERIC_PRED.search(quoted)
        if m:
            add("술어", n, "주어에 맞는 술어인지 보세요(✕ 온도는 ~를 말합니다 → ○ 온도는 ~를 다루는 개념입니다)", around(s, quoted, m.start()))
        m = VAGUE.search(quoted)
        if m:
            add("AI 낱말", n, f"「{m.group(0)}」: 사람은 이런 말을 안 해요. 빼요", around(s, quoted, m.start()))
        for m in EN_PAREN.finditer(s):
            add("영어 괄호", n, f"영어 괄호 {m.group(0)}: 독자가 아는 말이면 빼요", around(s, s, m.start()))
        if DASH.search(s):
            add("줄표", n, "줄표(긴 가로줄 · 엠 대시) → 마침표 · 쉼표", s)
        if EMOJI.search(s):
            add("이모지", n, "이모지를 빼요", s)

    many = len(num_hits) >= 3
    for n, w, snip, is_head in num_hits:
        if is_head or many:
            add("숫자 묶음", n, f"「{w}」: 숫자로 묶어 강조하는 버릇이에요{' (제목)' if is_head else f' (글 전체에 {len(num_hits)}번)'}", snip)

    cites = sum(len(CITE_PAREN.findall(s)) for _, s in lines)
    report["citations"] = cites
    per_k = cites / max(1, report["chars"]) * 1000
    if cites >= 3 and per_k > 2:
        add("출처", 0, f"출처 괄호가 {cites}개(1,000자에 {per_k:.1f}개)예요: 주장을 바로 받치는 것만 남기고, 곁가지 연구는 빼요", "")
    return report


def render(name, r):
    out = [f"■ {name}  문장 {r['sentences']}개 · 글자 {r['chars']}자"]
    e = r["endings"]
    order = ["니다", "요", "죠", "권유", "물음", "까닭", "다", "기타"]
    out.append("  어미: " + " · ".join(f"{k} {e[k]}" for k in order if e.get(k)) + f"  (「~니다」 {int(r['nida_ratio'] * 100)}%, 가장 길게 이어진 것 {r['nida_longest_run']}번)")
    if r["nida_ratio"] >= 0.8 and r["sentences"] >= 8:
        out.append("  → 「~니다」가 너무 많아요. 너덧 문장에 하나씩 결이 다른 어미를 섞어 보세요(references/endings.md).")
    by = {}
    for f in r["findings"]:
        by.setdefault(f["kind"], []).append(f)
    if not by:
        out.append("  걸린 것이 없어요.")
    for kind, fs in by.items():
        out.append(f"  [{kind}] {len(fs)}곳")
        for f in fs[:12]:
            where = f"{f['line']}줄" if f["line"] else "글 전체"
            out.append(f"    {where}: {f['msg']}" + (f"\n        「{f['snippet']}」" if f["snippet"] else ""))
        if len(fs) > 12:
            out.append(f"    … {len(fs) - 12}곳 더")
    return "\n".join(out)


def main(argv):
    as_json = "--json" in argv
    files = [a for a in argv if a != "--json"]
    docs = []
    if files:
        for f in files:
            with open(f, encoding="utf-8") as fh:
                docs.append((f, unicodedata.normalize("NFC", fh.read())))
    else:
        docs.append(("(입력)", unicodedata.normalize("NFC", sys.stdin.read())))
    results = [(n, check(t)) for n, t in docs]
    if as_json:
        print(json.dumps({n: r for n, r in results}, ensure_ascii=False, indent=1))
    else:
        print("\n\n".join(render(n, r) for n, r in results))


if __name__ == "__main__":
    main(sys.argv[1:])
