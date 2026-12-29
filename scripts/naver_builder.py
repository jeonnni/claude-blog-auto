"""
네이버 블로그에 복붙하기 좋은 형태로 결과물을 만든다.

두 가지를 만든다:
  1) 원고 텍스트 파일 (.md)  — 백업 및 이력용
  2) 복붙용 HTML 페이지      — GitHub Pages에서 열어 바로 복사

저장할 때 safety_check 로 판정해서 approved / review / rejected 폴더로 나눈다.
"""
import os
import re
from datetime import datetime
from html import escape

import config
from scripts import safety_check

NAVER_DIR = "docs/naver"


def make_slug(title: str) -> str:
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    ascii_part = re.sub(r"[^a-zA-Z0-9]+", "-", title).strip("-").lower()[:24]
    return f"{stamp}-{ascii_part}" if ascii_part else stamp


def split_by_images(body_text: str):
    """
    본문을 [[IMG:kind]] 기준으로 쪼개서
    [("text", "내용"), ("image", "thumbnail"), ...] 형태로 반환
    """
    parts = []
    pattern = re.compile(r"\[\[IMG:\s*([a-zA-Z_]+)\s*\]\]")
    last = 0

    for match in pattern.finditer(body_text):
        text_chunk = body_text[last:match.start()].strip()
        if text_chunk:
            parts.append(("text", text_chunk))
        parts.append(("image", match.group(1).strip().lower()))
        last = match.end()

    tail = body_text[last:].strip()
    if tail:
        parts.append(("text", tail))

    return parts


def build_markdown(article, images, topic_info, slug):
    """백업용 마크다운 원고"""
    lines = [
        f"# {article['title']}",
        "",
        "## 제목 후보",
    ]
    for i, t in enumerate(article.get("title_options", []), 1):
        lines.append(f"{i}. {t}")

    lines += [
        "",
        "## 태그",
        " ".join(f"#{t.replace(' ', '')}" for t in article.get("tags", [])),
        "",
        "## 본문",
        "",
    ]

    for kind, value in split_by_images(article["body_text"]):
        if kind == "text":
            lines.append(value)
            lines.append("")
        else:
            img = images.get(value)
            if img:
                lines.append(f"![{img['alt']}]({img['url']})")
                lines.append(f"`사진 파일: {os.path.basename(img['file'])}`")
                lines.append("")

    source_title = topic_info.get("source_title", "")
    source_link = topic_info.get("source_link", "")
    if source_title:
        lines += ["---", "", f"참고 기사: {source_title}", source_link, ""]

    return "\n".join(lines)


VERDICT_BANNER = {
    safety_check.REVIEW: "검토 필요 — Claude에게 2차 검증을 받은 뒤 발행하세요",
    safety_check.REJECTED: "반려됨 — 발행하지 마세요",
}


def build_verdict_banner(safety):
    """통과하지 못한 원고 맨 위에 붙는 경고"""
    message = VERDICT_BANNER.get(safety["verdict"])
    if not message:
        return ""
    reasons = "".join(f"<li>{escape(r)}</li>" for r in safety["reasons"])
    return (
        f'<div class="verdict {safety["verdict"]}"><b>{message}</b>'
        f'<ol>{reasons}</ol></div>'
    )


def build_paste_page(article, images, topic_info, slug, safety):
    """GitHub Pages에서 열어 바로 복사할 수 있는 HTML"""
    title = escape(article["title"])
    today = datetime.now().strftime("%Y년 %m월 %d일 %H:%M")

    # 제목 후보
    title_opts = "".join(
        f'<li><span class="t">{escape(t)}</span>'
        f'<button class="copy" data-copy="{escape(t)}">복사</button></li>'
        for t in article.get("title_options", [])
    )

    # 태그
    tag_line = " ".join(f"#{t.replace(' ', '')}" for t in article.get("tags", []))

    # 본문 블록
    blocks = []
    img_no = 0
    for kind, value in split_by_images(article["body_text"]):
        if kind == "text":
            html_text = escape(value).replace("\n", "<br>")
            blocks.append(
                f'<div class="block text">'
                f'<div class="body">{html_text}</div>'
                f'<button class="copy" data-copy="{escape(value)}">이 부분 복사</button>'
                f'</div>'
            )
        else:
            img = images.get(value)
            if not img:
                continue
            img_no += 1
            fname = os.path.basename(img["file"])
            blocks.append(
                f'<div class="block img">'
                f'<div class="imgno">사진 {img_no}</div>'
                f'<img src="../../images/{fname}" alt="{escape(img["alt"])}">'
                f'<div class="fname">{fname}</div>'
                f'<a class="dl" href="../../images/{fname}" download>사진 저장</a>'
                f'</div>'
            )

    body_blocks = "\n".join(blocks)

    # 전체 본문 (사진 자리 표시 포함)
    full_text = article["body_text"]
    for kind in ("thumbnail", "diagram", "compare", "steps", "summary"):
        full_text = full_text.replace(f"[[IMG:{kind}]]", f"( 사진 여기 — {kind} )")

    source_title = escape(topic_info.get("source_title", ""))
    source_link = escape(topic_info.get("source_link", ""))
    source_html = ""
    if source_title:
        source_html = (
            f'<div class="source">참고 기사: '
            f'<a href="{source_link}" target="_blank" rel="noopener">{source_title}</a></div>'
        )

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} — 네이버 원고</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 24px 16px 80px;
    font-family: -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo",
                 "Malgun Gothic", sans-serif;
    background: #F6F7F9; color: #1F2937; line-height: 1.75;
  }}
  .wrap {{ max-width: 720px; margin: 0 auto; }}
  .head {{
    background: #03C75A; color: #fff; padding: 20px 22px;
    border-radius: 14px; margin-bottom: 20px;
  }}
  .head h1 {{ margin: 0 0 6px; font-size: 20px; line-height: 1.45; }}
  .head .date {{ font-size: 13px; opacity: .9; }}
  .card {{
    background: #fff; border-radius: 14px; padding: 18px 20px;
    margin-bottom: 16px; border: 1px solid #E5E7EB;
  }}
  .card h2 {{
    margin: 0 0 12px; font-size: 15px; color: #6B7280;
    font-weight: 700; letter-spacing: .3px;
  }}
  ul {{ margin: 0; padding: 0; list-style: none; }}
  ul li {{
    display: flex; align-items: center; gap: 10px;
    padding: 9px 0; border-bottom: 1px solid #F3F4F6;
  }}
  ul li:last-child {{ border-bottom: 0; }}
  ul li .t {{ flex: 1; font-size: 15px; }}
  .copy {{
    border: 0; background: #EEF2FF; color: #4F46E5;
    padding: 7px 13px; border-radius: 8px; font-size: 13px;
    cursor: pointer; white-space: nowrap; font-weight: 600;
  }}
  .copy:hover {{ background: #E0E7FF; }}
  .copy.done {{ background: #DCFCE7; color: #16A34A; }}
  .tags {{ color: #2563EB; font-size: 14px; word-break: keep-all; }}
  .block {{
    background: #fff; border: 1px solid #E5E7EB;
    border-radius: 14px; padding: 16px 18px; margin-bottom: 12px;
  }}
  .block.text .body {{ font-size: 15.5px; margin-bottom: 12px; }}
  .block.img {{ text-align: center; background: #FAFBFC; }}
  .block.img img {{
    width: 100%; height: auto; border-radius: 10px; display: block;
  }}
  .imgno {{
    font-size: 12px; color: #9CA3AF; margin-bottom: 8px;
    font-weight: 700; letter-spacing: .5px;
  }}
  .fname {{
    font-size: 12px; color: #9CA3AF; margin-top: 8px;
    font-family: ui-monospace, Menlo, monospace;
  }}
  .dl {{
    display: inline-block; margin-top: 10px; padding: 8px 16px;
    background: #F3F4F6; color: #374151; border-radius: 8px;
    text-decoration: none; font-size: 13px; font-weight: 600;
  }}
  .source {{
    font-size: 13px; color: #9CA3AF; margin-top: 22px;
    padding-top: 14px; border-top: 1px solid #E5E7EB;
  }}
  .source a {{ color: #6B7280; }}
  .allbar {{
    position: fixed; left: 0; right: 0; bottom: 0;
    background: #fff; border-top: 1px solid #E5E7EB;
    padding: 12px 16px; text-align: center;
  }}
  .allbar button {{
    width: 100%; max-width: 720px; padding: 14px;
    background: #03C75A; color: #fff; border: 0;
    border-radius: 10px; font-size: 15px; font-weight: 700; cursor: pointer;
  }}
  .allbar button.done {{ background: #16A34A; }}
  .guide {{
    background: #FFFBEB; border: 1px solid #FDE68A;
    border-radius: 12px; padding: 14px 18px; margin-bottom: 16px;
    font-size: 14px; color: #92400E;
  }}
  .guide b {{ display: block; margin-bottom: 6px; }}
  .verdict {{
    border-radius: 12px; padding: 14px 18px; margin-bottom: 16px;
    font-size: 14px; border: 1px solid;
  }}
  .verdict.review {{ background: #FFF7ED; border-color: #FDBA74; color: #9A3412; }}
  .verdict.rejected {{ background: #FEF2F2; border-color: #FCA5A5; color: #991B1B; }}
  .verdict ol {{ margin: 6px 0 0; padding-left: 20px; }}
</style>
</head>
<body>
<div class="wrap">

  <div class="head">
    <h1>{title}</h1>
    <div class="date">{today} 생성</div>
  </div>

  {build_verdict_banner(safety)}
  <div class="guide">
    <b>이렇게 쓰면 됩니다</b>
    네이버 블로그 글쓰기를 연 뒤, 아래 본문을 순서대로 복사해 붙여넣고
    사진 자리에는 저장한 이미지를 올리면 됩니다.
  </div>

  <div class="card">
    <h2>제목 후보</h2>
    <ul>{title_opts}</ul>
  </div>

  <div class="card">
    <h2>태그</h2>
    <div class="tags">{escape(tag_line)}</div>
    <div style="margin-top:12px">
      <button class="copy" data-copy="{escape(tag_line)}">태그 전체 복사</button>
    </div>
  </div>

  <div class="card">
    <h2>본문</h2>
  </div>

  {body_blocks}

  {source_html}
</div>

<div class="allbar">
  <button id="all" data-copy="{escape(full_text)}">본문 전체 복사</button>
</div>

<script>
document.addEventListener('click', function (e) {{
  var btn = e.target.closest('[data-copy]');
  if (!btn) return;
  var text = btn.getAttribute('data-copy');
  var original = btn.textContent;

  function done() {{
    btn.textContent = '복사됨';
    btn.classList.add('done');
    setTimeout(function () {{
      btn.textContent = original;
      btn.classList.remove('done');
    }}, 1400);
  }}

  if (navigator.clipboard && window.isSecureContext) {{
    navigator.clipboard.writeText(text).then(done);
  }} else {{
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    try {{ document.execCommand('copy'); done(); }} catch (err) {{}}
    document.body.removeChild(ta);
  }}
}});
</script>
</body>
</html>"""


LIST_LIMIT = 40

LIST_CSS = """
  * { box-sizing:border-box; }
  body {
    margin:0; padding:24px 16px 48px;
    font-family:-apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo",
                "Malgun Gothic", sans-serif;
    background:#F6F7F9; color:#1F2937; line-height:1.5;
    word-break:keep-all; overflow-wrap:anywhere;
  }
  .wrap { max-width:720px; margin:0 auto; }
  h1 { font-size:20px; margin:0 0 20px; }
  h2 { font-size:17px; margin:0 0 12px; }
  h2 small { font-size:14px; font-weight:600; opacity:.75; margin-left:4px; }
  section { margin-bottom:32px; }
  .desc { font-size:13px; color:#6B7280; margin:-6px 0 12px; }
  ul { list-style:none; margin:0; padding:0; }
  li {
    background:#fff; border:1px solid #E5E7EB; border-radius:12px;
    padding:14px 16px; margin-bottom:10px;
  }
  li a {
    display:block; color:#1F2937; text-decoration:none;
    font-size:15px; font-weight:600;
  }
  .date { font-size:12px; color:#6B7280; }
  .reasons { margin:8px 0 0; padding-left:18px; font-size:13px; list-style:disc; }
  li .reasons li {
    background:none; border:0; border-radius:0; padding:0; margin:0 0 2px;
  }
  .empty { color:#6B7280; text-align:center; padding:24px 0; font-size:14px; }
  .approved {
    background:#03C75A; border-radius:16px; padding:20px 16px 10px;
  }
  .approved h2 { font-size:22px; color:#fff; }
  .approved .desc { color:#fff; font-size:14px; }
  .approved li { border:0; padding:18px; }
  .approved li a { font-size:18px; line-height:1.45; }
  .approved .empty { color:#fff; }
  .approved .publish {
    display:flex; align-items:center; gap:10px; width:fit-content;
    min-height:44px; margin:8px 0 -8px; padding-right:12px;
    font-size:15px; font-weight:600; cursor:pointer;
  }
  .approved .publish input {
    width:24px; height:24px; margin:0; accent-color:#03C75A; cursor:pointer;
  }
  .approved li.done { opacity:.5; }
  .approved li.done > a { text-decoration:line-through; }
  .review li { border-left:4px solid #F59E0B; }
  .review .reasons { color:#9A3412; }
  .rejected li { border-left:4px solid #EF4444; }
  .rejected .reasons { color:#991B1B; }
  .link { color:#4B5563; font-size:14px; font-weight:600; }
"""


# 발행 완료 토글. 상태는 이 브라우저의 localStorage 에만 저장된다.
PUBLISHED_SCRIPT = """<script>
(function () {
  var KEY = 'naver_published_posts';
  var section = document.querySelector('section.approved');
  var list = section.querySelector('ul');
  if (!list) return;
  var count = section.querySelector('h2 small');
  var total = count.textContent;
  var cards = Array.from(list.children);

  function load() {
    try {
      var saved = JSON.parse(localStorage.getItem(KEY));
      return Array.isArray(saved) ? saved : [];
    } catch (err) { return []; }
  }

  function render(published) {
    var done = [], todo = [];
    cards.forEach(function (card) {
      var on = published.indexOf(card.dataset.file) !== -1;
      card.classList.toggle('done', on);
      card.querySelector('.publish input').checked = on;
      (on ? done : todo).push(card);
    });
    todo.concat(done).forEach(function (card) { list.appendChild(card); });
    count.textContent = total + (done.length ? ' (완료 ' + done.length + '건)' : '');
  }

  list.addEventListener('change', function (e) {
    var file = e.target.closest('li').dataset.file;
    var published = load().filter(function (f) { return f !== file; });
    if (e.target.checked) published.push(file);
    try {
      localStorage.setItem(KEY, JSON.stringify(published));
    } catch (err) {
      alert('이 브라우저에서는 발행 완료 상태를 저장할 수 없습니다.');
    }
    render(published);
  });

  window.addEventListener('storage', function () { render(load()); });
  render(load());
})();
</script>"""


def _list_page(title, content):
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>{LIST_CSS}</style>
</head>
<body>
<div class="wrap">
  <h1>{title}</h1>
{content}
</div>
</body>
</html>"""


def _section(heading, desc, css_class, entries, empty, publishable=False):
    """
    원고 목록 한 묶음. 판정 도입 전 원고는 docs/naver 바로 아래에 있다.
    publishable 이면 발행 완료 체크박스를 달고, 완료 건수가 맞도록 전체를 보여준다.
    """
    items = []
    for e in reversed(entries if publishable else entries[-LIST_LIMIT:]):
        folder = f'{e["verdict"]}/' if e.get("verdict") else ""
        reasons = "".join(f"<li>{escape(r)}</li>" for r in e.get("reasons", []))
        file_attr = f' data-file="{escape(e["slug"])}.html"' if publishable else ""
        items.append(
            f'<li{file_attr}><a href="{folder}{escape(e["slug"])}.html">{escape(e["title"])}</a>'
            f'<span class="date">{escape(e["created_at"][:16].replace("T", " "))}</span>'
            + (f'<ul class="reasons">{reasons}</ul>' if reasons else "")
            + ('<label class="publish"><input type="checkbox">발행함</label>'
               if publishable else "")
            + "</li>"
        )
    body = f'<ul>{"".join(items)}</ul>' if items else f'<div class="empty">{empty}</div>'
    return (
        f'  <section class="{css_class}">\n'
        f'  <h2>{heading} <small>{len(entries)}건</small></h2>\n'
        f'  <p class="desc">{desc}</p>\n'
        f'  {body}\n'
        f'  </section>'
    )


def _by_verdict(entries, verdict):
    return [e for e in entries if e.get("verdict") == verdict]


def build_index(entries):
    """원고 목록 페이지 — 발행 가능한 원고를 맨 위에 크게"""
    rejected_count = len(_by_verdict(entries, safety_check.REJECTED))
    sections = [
        _section(
            "오늘 발행 가능 원고", "자동 검증을 통과했습니다. 열어서 바로 복붙하세요.",
            "approved", _by_verdict(entries, safety_check.APPROVED),
            "발행 가능한 원고가 아직 없습니다.", publishable=True,
        ),
        _section(
            "검토 필요 원고", "Claude에게 2차 검증을 받은 뒤 발행하세요.",
            "review", _by_verdict(entries, safety_check.REVIEW),
            "검토할 원고가 없습니다.",
        ),
        f'  <section><a class="link" href="rejected.html">'
        f'반려된 원고 {rejected_count}건과 사유 보기</a></section>',
    ]

    unchecked = _by_verdict(entries, None)
    if unchecked:
        sections.append(_section(
            "이전 원고", "자동 검증 도입 전에 만든 원고입니다. 검증되지 않았습니다.",
            "unchecked", unchecked, "",
        ))
    sections.append(PUBLISHED_SCRIPT)
    return _list_page("네이버 원고 목록", "\n".join(sections))


def build_rejected_page(entries):
    """반려된 원고와 사유"""
    return _list_page("반려된 원고", "\n".join([
        '  <section><a class="link" href="index.html">원고 목록으로 돌아가기</a></section>',
        _section(
            "반려 사유 기록", "발행하지 않는 원고입니다.",
            "rejected", _by_verdict(entries, safety_check.REJECTED),
            "반려된 원고가 없습니다.",
        ),
    ]))


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def write_list_pages(naver_history):
    _write(os.path.join(NAVER_DIR, "index.html"), build_index(naver_history))
    _write(os.path.join(NAVER_DIR, "rejected.html"), build_rejected_page(naver_history))


def _image_texts(value):
    """사진 안에 그려지는 문구를 모두 모은다"""
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        return "\n".join(_image_texts(v) for v in value)
    return str(value)


def save_all(article, images, topic_info, slug, naver_history):
    """
    원고를 판정해 해당 폴더에 저장하고 목록 페이지를 갱신한다.
    naver_history 의 해당 원고 항목에 verdict 와 reasons 를 기록한다.
    """
    markdown = build_markdown(article, images, topic_info, slug)
    safety = safety_check.check(markdown, {
        "title": article["title"],
        "source_title": topic_info.get("source_title", ""),
        "source_link": topic_info.get("source_link", ""),
        "extra_text": _image_texts(article.get("images") or {}),
    })
    verdict = safety["verdict"]

    for entry in naver_history:
        if entry.get("slug") == slug:
            entry["verdict"] = verdict
            entry["reasons"] = safety["reasons"]

    md_path = os.path.join(NAVER_DIR, verdict, f"{slug}.md")
    html_path = os.path.join(NAVER_DIR, verdict, f"{slug}.html")
    _write(md_path, markdown)
    _write(html_path, build_paste_page(article, images, topic_info, slug, safety))
    write_list_pages(naver_history)

    page_url = (
        f"https://{config.GITHUB_USER}.github.io/"
        f"{config.GITHUB_REPO}/naver/{verdict}/{slug}.html"
    )
    return {"md": md_path, "html": html_path, "url": page_url, **safety}
