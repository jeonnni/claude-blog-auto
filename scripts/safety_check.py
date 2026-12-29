"""
네이버 원고 자동 안전성 검증.

판정:
  approved  바로 복붙해서 발행 가능
  review    사람(또는 Claude)의 2차 검증 필요
  rejected  발행 금지

CLI:
    python scripts/safety_check.py <markdown_file> [meta_json]

    meta_json 은 JSON 파일 경로 또는 JSON 문자열.
    생략하면 제목과 참고 기사 URL을 마크다운에서 읽는다.
    종료 코드: rejected 1, 입력 오류 2, 그 외 0
"""
import json
import os
import re
import sys

APPROVED = "approved"
REVIEW = "review"
REJECTED = "rejected"
VERDICTS = (APPROVED, REVIEW, REJECTED)

MIN_BODY_LENGTH = 300

# ─────────────────────────────────────────────
# 금지 주제 — 하나라도 있으면 반려
# ─────────────────────────────────────────────
BANNED_TOPICS = {
    "법률": [
        "상표 출원", "상표권", "특허 출원", "계약서", "독소조항",
        "저작권 등록", "저작권 침해", "내용증명", "소송", "변호사",
    ],
    # "진단", "치료", "처방"은 단독으로 쓰면 진료 준비용 활용법 글까지 걸려서
    # 의료 조언에 가까운 복합어만 막는다
    "의료": [
        "건강 진단", "증상 진단", "의료 진단", "AI 진단", "자동 진단",
        "치료법", "치료 방법", "치료 가이드", "처방전 해석", "약 처방",
        "약물 복용", "건강검진 결과", "증상 해석",
    ],
    "금융/투자": [
        "재무제표", "주식 추천", "종목 추천", "투자 추천", "보험금 청구",
        "세금 신고", "연말정산 공제", "절세", "환급금",
    ],
    "자해/민감": ["자살", "자해", "섭식장애"],
    "신체/다이어트": ["체지방 감량", "칼로리 조절", "다이어트 식단"],
    "상업적 이용 안내": ["상업 이용", "상업적 이용"],
    "보안/범죄": ["몰카", "몰래카메라", "불법촬영"],
}

# 위험 확정 표현 — 하나라도 있으면 반려
RISKY_CLAIMS = ["100% 효과", "무조건 성공", "완벽 보장", "절대 안전", "반드시 환급"]

# 최종 제목에 있으면 검토로 보낼 단어. 본문이나 제목 후보에만 있으면 무시한다
TITLE_REVIEW_WORDS = ["자가진단", "진단", "치료", "처방", "질병", "증상"]

# 활용법 프레임 — 하나 이상 있어야 자동 통과
HOWTO_FRAMES = [
    "프롬프트", "활용법", "활용하는 법", "쓰는 법", "만드는 법",
    "꿀팁", "노하우", "자동화",
]

# 다른 단어의 일부로 걸리는 경우 제외: 키워드 바로 앞에 이 글자가 오면 무시
# 예) "투자해서", "혼자해도", "각자해결", "글자해석", "숫자해독", "한자해석"
IGNORE_IF_PRECEDED_BY = {"자해": "투혼각글숫한"}

SOURCE_FOOTER = re.compile(r"\n---\s*\n+참고 기사:(?P<source>.*)\Z", re.DOTALL)


def _pattern(keyword):
    """띄어쓰기 차이("상표 출원"/"상표출원")는 같은 표현으로 본다."""
    body = r"\s*".join(re.escape(word) for word in keyword.split())
    before = IGNORE_IF_PRECEDED_BY.get(keyword)
    return re.compile((f"(?<![{before}])" if before else "") + body)


def _find(keywords, text):
    return [k for k in keywords if _pattern(k).search(text)]


def _split_source(markdown):
    """원고와 맨 아래 참고 기사 영역을 분리"""
    match = SOURCE_FOOTER.search(markdown)
    if not match:
        return markdown, ""
    return markdown[:match.start()], match.group("source")


def _strip_images(text):
    """이미지는 대체 텍스트만 남기고 주소와 파일명을 제거"""
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return re.sub(r"^`사진 파일:.*`$", "", text, flags=re.MULTILINE)


def _body_length(content):
    """제목·태그·이미지를 뺀 본문 글자 수(공백 포함)"""
    parts = re.split(r"^## 본문\s*$", content, maxsplit=1, flags=re.MULTILINE)
    body = parts[1] if len(parts) == 2 else re.sub(r"\A\s*# .*", "", content)
    body = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", body)
    body = _strip_images(body)
    return len(re.sub(r"\n{2,}", "\n", body).strip())


def check(markdown, meta=None):
    """
    원고를 판정한다.

    meta (모두 선택):
      title         제목
      source_title  참고 기사 제목
      source_link   참고 기사 URL
      extra_text    마크다운에 없지만 함께 발행되는 글자(사진 속 문구 등)
    """
    meta = meta or {}
    markdown = markdown.replace("\r\n", "\n")
    content, source = _split_source(markdown)

    title = str(meta.get("title") or "").strip()
    if not title:
        heading = re.match(r"\s*# (.+)", content)
        title = heading.group(1).strip() if heading else ""

    text = "\n".join([
        title,
        _strip_images(content),
        str(meta.get("extra_text") or ""),
    ])

    if "source_link" in meta:
        source_link = str(meta["source_link"] or "").strip()
    else:
        found = re.search(r"https?://\S+", source)
        source_link = found.group(0) if found else ""
    source_title = str(
        meta.get("source_title") or source.strip().split("\n")[0]
    ).strip()

    reasons, notes = [], []

    # 1. 반려 조건
    for topic, keywords in BANNED_TOPICS.items():
        reasons += [f'금지 주제({topic}): "{k}"' for k in _find(keywords, text)]
    reasons += [f'위험 확정 표현: "{k}"' for k in _find(RISKY_CLAIMS, text)]

    length = _body_length(content)
    notes.append(f"본문 {length}자")
    if length < MIN_BODY_LENGTH:
        reasons.append(f"본문이 {MIN_BODY_LENGTH}자 미만 ({length}자)")

    # 참고 기사 제목은 발행되는 글이 아니므로 반려하지 않고 알리기만 한다
    in_source = [
        k for keywords in BANNED_TOPICS.values() for k in _find(keywords, source_title)
    ]
    if in_source:
        notes.append(f"참고 기사 제목에 금지 주제 키워드: {', '.join(in_source)}")

    frames = _find(HOWTO_FRAMES, text)
    if frames:
        notes.append(f"활용법 프레임: {', '.join(frames)}")

    if reasons:
        return {"verdict": REJECTED, "reasons": reasons, "notes": notes}

    # 2. 검토 조건
    reasons += [f'제목에 의료 관련 단어: "{w}"' for w in _find(TITLE_REVIEW_WORDS, title)]
    if not re.match(r"https?://\S+", source_link):
        reasons.append("참고 기사 URL 없음")
    if not frames:
        reasons.append("활용법 프레임 키워드 없음")

    verdict = REVIEW if reasons else APPROVED
    return {"verdict": verdict, "reasons": reasons, "notes": notes}


def _load_meta(arg):
    if arg.lstrip().startswith("{"):
        meta = json.loads(arg)
    else:
        with open(arg, encoding="utf-8") as f:
            meta = json.load(f)
    if not isinstance(meta, dict):
        raise ValueError("meta_json 은 JSON 객체여야 합니다.")
    return meta


def main(argv):
    if len(argv) not in (2, 3):
        print(
            f"사용법: python {os.path.basename(argv[0])} <markdown_file> [meta_json]",
            file=sys.stderr,
        )
        return 2

    try:
        with open(argv[1], encoding="utf-8") as f:
            markdown = f.read()
        meta = _load_meta(argv[2]) if len(argv) == 3 else {}
    except (OSError, ValueError) as e:
        print(f"입력 오류: {e}", file=sys.stderr)
        return 2

    result = check(markdown, meta)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["verdict"] == REJECTED else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
