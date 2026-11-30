#!/usr/bin/env python3
"""한국어 바이브코딩 디자인 하네스.

디자인 모드: 생성 → Playwright 스크린샷 → 비전 검토 → 지시대로 수정 루프.
"""
import argparse, base64, json, os, pathlib, re, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from capture import capture, data_uri

ROOT = pathlib.Path(__file__).resolve().parent
_cfg = ROOT / "config.json"
if not _cfg.exists():
    sys.exit("config.json이 없습니다. config.example.json을 복사해 base_url·model을 채우세요.")
CFG = json.loads(_cfg.read_text(encoding="utf-8"))
PROMPTS = {k: (ROOT / "prompts" / f"{k}.md").read_text(encoding="utf-8")
           for k in ("system", "designer", "override", "review", "merge", "vote", "proofread")}


def call(messages, temperature):
    max_tokens = CFG["max_tokens"]
    while True:
        body = {
            "model": CFG["model"],
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        req = urllib.request.Request(
            CFG["base_url"].rstrip("/") + "/chat/completions",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=CFG["timeout_sec"]) as r:
                choice = json.load(r)["choices"][0]
        except urllib.error.HTTPError:
            if max_tokens > CFG["max_tokens"]:
                max_tokens = CFG["max_tokens"]
                continue
            raise
        content = (choice.get("message") or {}).get("content")
        finished = choice.get("finish_reason")
        if finished == "length" and max_tokens < CFG["max_tokens_hard_cap"]:
            max_tokens = min(max_tokens * 2, CFG["max_tokens_hard_cap"])
            print(f"[재생성] 토큰 예산이 소진되었습니다. max_tokens를 {max_tokens}(으)로 올려 다시 호출합니다.")
            continue
        if finished == "length":
            print("[경고] 상한 예산에서도 출력이 절단되었습니다. 반환 내용을 판독 검증에 넘깁니다.")
        if content and content.strip():
            return content.strip()
        return content.strip() if content else ""


def proofread(text):
    if not text.strip():
        return text
    return call(
        [{"role": "system", "content": PROMPTS["proofread"]},
         {"role": "user", "content": text}],
        CFG["temperature"]["proofread"],
    )


def image_part(uri):
    return {"type": "image_url", "image_url": {"url": uri}}


def turn(history, raw):
    fixed = proofread(raw)
    if fixed != raw.strip():
        print(f"[입력 교정] {fixed}")
    history.append({"role": "user", "content": fixed})
    reply = proofread(
        call([{"role": "system", "content": PROMPTS["system"]}] + history,
             CFG["temperature"]["answer"]))
    history.append({"role": "assistant", "content": reply})
    return reply


def load_source(source, work):
    """기준 입력을 (참고 스크린샷 data_uri, 참고 코드, 기준 상호작용 기록)으로 변환한다."""
    p = pathlib.Path(source)
    if p.is_file():
        if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
            return data_uri(p), "", []
        code = p.read_text(encoding="utf-8", errors="replace")
        if p.suffix.lower() in {".html", ".htm"}:
            r = capture(p, work / "base.png", CFG["viewport"])
            return data_uri(r["screenshot"]), code, r.get("interactions", [])
        return "", code, []
    r = capture(source, work / "base.png", CFG["viewport"])
    return data_uri(r["screenshot"]), "", r.get("interactions", [])


def extract_block(text, lang="html"):
    m = re.search(rf"```{lang}\s*", text, re.I) or re.search(r"```\s*", text)
    if not m:
        return text.strip()
    body = text[m.end():]
    end = body.rfind("```")
    return (body[:end] if end != -1 else body).strip()


def assemble_override(original_html, css):
    """원본 페이지의 </head> 직전에 오버레이 스타일시트를 주입한다."""
    style = f'\n<style id="resigner-override">\n{css}\n</style>\n'
    i = original_html.rfind("</head>")
    if i == -1:
        return original_html + style
    return original_html[:i] + style + original_html[i:]


def merge_items(items):
    numbered = "\n".join(f"{i}:{x}" for i, x in enumerate(items, 1))
    merged = call([{"role": "system", "content": PROMPTS["merge"]},
                   {"role": "user", "content": f"지적 사항:\n{numbered}"}],
                  CFG["temperature"]["proofread"])
    out = [m.group(1).strip() for m in re.finditer(r"^\s*\d+\s*[:.]\s*(.+)$", merged, re.M)]
    return out or items


def review(request, shot_uri, base_uri, errors, interactions, base_interactions, agents):
    """N명 병렬 합의 검수: 전원 PASS여야 통과, 지적은 전원 동의 항목만 인정."""
    parts = [{"type": "text", "text": f"원 요청:\n{request}"}]
    if base_uri:
        parts += [{"type": "text", "text": "기준(개선 전) 스크린샷:"}, image_part(base_uri)]
    parts += [{"type": "text", "text": "생성 결과 스크린샷:"}, image_part(shot_uri),
              {"type": "text", "text": "콘솔/네트워크 오류:\n" + ("\n".join(errors) or "없음")
               + "\n버튼 클릭 상호작용 기록:\n" + ("\n".join(interactions) if interactions else "기록 없음")
               + ("\n\n기준(개선 전) 상호작용 기록:\n" + "\n".join(base_interactions) if base_interactions else "")}]
    t = CFG["temperature"]["review"]
    with ThreadPoolExecutor(max_workers=agents) as ex:
        verdicts = list(ex.map(lambda _: call(
            [{"role": "system", "content": PROMPTS["review"]},
             {"role": "user", "content": parts}], t), range(agents)))
    fails = [v for v in verdicts if not v.lstrip().upper().startswith("PASS")]
    if not fails:
        return "PASS"
    items = []
    for v in fails:
        for line in v.splitlines()[1:]:
            text = re.sub(r"^[-*\d. ]+", "", line).strip()
            if text and text not in items:
                items.append(text)
    items = merge_items(items)
    ballot = parts + [{"type": "text", "text": "지적 사항:\n"
                       + "\n".join(f"{i}:{x}" for i, x in enumerate(items, 1))}]
    with ThreadPoolExecutor(max_workers=agents) as ex:
        ballots = list(ex.map(lambda _: call(
            [{"role": "system", "content": PROMPTS["vote"]},
             {"role": "user", "content": ballot}], t), range(agents)))
    agreed = [x for i, x in enumerate(items, 1)
              if all(re.search(rf"^\s*{i}\s*[:.]?\s*동의", b, re.M) for b in ballots)]
    if not agreed:
        return "PASS"
    return "FAIL\n" + "\n".join(f"- {x}" for x in agreed)


def design_cli(argv):
    ap = argparse.ArgumentParser(prog="harness.py design",
                                 description="디자인 작성·개선: 생성 → 스크린샷 → 비전 검토 → 수정")
    ap.add_argument("request")
    ap.add_argument("--source", help="기준: 사이트 URL, 이미지, 코드/html 파일 경로")
    ap.add_argument("--rounds", type=int, default=CFG["review_rounds"], help="FAIL 시 추가 수정 라운드 수")
    ap.add_argument("--agents", type=int, default=CFG["review_agents"], help="합의 검수 에이전트 수")
    ap.add_argument("--work", help="작업 폴더: 모든 생성·수정은 이 안에서만 일어난다")
    args = ap.parse_args(argv)

    if args.work:
        work = pathlib.Path(args.work).resolve()
    else:
        work = ROOT / "work" / f"{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}"
        if args.source and pathlib.Path(args.source).is_file():
            print(f"원본 파일은 수정하지 않습니다. 작업 폴더: {work}")
            try:
                ans = input("이 작업 폴더로 진행할까요? (y/n): ").strip().lower()
            except EOFError:
                ans = "y"
            if ans not in ("y", "yes"):
                sys.exit("취소되었습니다.")
    work.mkdir(parents=True, exist_ok=True)
    request = proofread(args.request)
    base_uri, base_code, base_interactions = load_source(args.source, work) if args.source else ("", "", [])
    override_mode = bool(args.source) and pathlib.Path(args.source).is_file() and pathlib.Path(args.source).suffix.lower() in {".html", ".htm"}
    orig_html = base_code if override_mode else ""

    parts = [{"type": "text", "text": request}]
    if base_uri:
        parts += [{"type": "text", "text": "기준 스크린샷을 유지할 구조·내용의 참고로 사용한다."}, image_part(base_uri)]
    if base_code:
        parts.append({"type": "text", "text": f"기준 코드:\n```\n{base_code[:CFG['max_context_chars']]}\n```"})
    messages = [{"role": "user", "content": parts}]

    verdict = html_file = None
    for i in range(1, args.rounds + 2):
        answer = call([{"role": "system", "content": PROMPTS["override"] if override_mode else PROMPTS["designer"]}] + messages,
                      CFG["temperature"]["answer"])
        html_file = work / f"v{i}.html"
        if override_mode:
            html_file.write_text(assemble_override(orig_html, extract_block(answer, "css")), encoding="utf-8")
        else:
            html_file.write_text(extract_block(answer, "html"), encoding="utf-8")
        cap = capture(html_file, work / f"v{i}.png", CFG["viewport"])
        verdict = review(request, data_uri(cap["screenshot"]), base_uri, cap["errors"], cap.get("interactions", []), base_interactions, args.agents)
        print(f"[v{i}] html: {html_file}\n     shot: {cap['screenshot']}")
        if verdict.lstrip().upper().startswith("PASS"):
            print(proofread("합의 검수를 통과했습니다. 아래가 최종 산출물입니다.") + f"\n{html_file}")
            return
        body = "\n".join(verdict.splitlines()[1:])
        print(f"검토: FAIL(합의 항목만 반영)\n{proofread(body)}")
        fix = [{"type": "text", "text": "현재 렌더링 상태:"}, image_part(data_uri(cap["screenshot"])),
               {"type": "text", "text": ("검토 결과를 그대로 고쳐 새 CSS 오버레이 블록을 출력한다." if override_mode
                                         else "검토 결과를 그대로 고쳐 새 HTML을 출력한다.")
                + ("\n콘솔 오류:\n" + "\n".join(cap["errors"]) if cap["errors"] else "")
                + ("\n상호작용 기록:\n" + "\n".join(cap.get("interactions", [])) if cap.get("interactions") else "")},
               {"type": "text", "text": verdict}]
        messages.append({"role": "assistant", "content": answer})
        messages.append({"role": "user", "content": fix})
    tail = "\n".join((verdict or "").splitlines()[1:])
    print(proofread("수정 라운드를 모두 사용했습니다. 마지막 판본은 검수를 통과하지 못한 상태이며, 최종 판본은 아래와 같습니다.")
          + f"\n{html_file}" + (f"\n\n{proofread(tail)}" if tail else ""))


def main():
    for s in (sys.stdin, sys.stdout):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")
    argv = sys.argv[1:]
    if argv and argv[0] == "design":
        design_cli(argv[1:])
        return
    ap = argparse.ArgumentParser(description="디자인 하네스")
    ap.add_argument("prompt", nargs="?", help="단발 실행 시 요청 텍스트")
    args = ap.parse_args(argv)

    history = []
    if args.prompt:
        print(turn(history, args.prompt))
        return
    print("디자인 하네스 (종료: /exit, 디자인: harness.py design \"요청\" [--source 기준])")
    while True:
        try:
            raw = input("당신 > ")
        except EOFError:
            break
        if raw.strip() in ("/exit", "/종료"):
            break
        print(f"하네스 > {turn(history, raw)}")


if __name__ == "__main__":
    main()
