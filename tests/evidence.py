"""Records what each test case sent and got back, and turns it into pictures and a table for a report."""

from __future__ import annotations

import datetime as dt
import functools
import html
import json
import platform
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List

RESULTS: List["Case"] = []


@dataclass
class Step:
    title: str
    request: str
    expected: str
    actual: str
    ok: bool


@dataclass
class Case:
    code: str
    name: str
    kind: str  # Automation, AI, Mock, or the type of attack
    level: str  # API or Hệ thống
    goal: str
    steps: List[Step] = field(default_factory=list)
    photos: List[Dict[str, Any]] = field(default_factory=list)
    error: str = ""

    @property
    def ok(self) -> bool:
        return bool(self.steps) and not self.error and all(s.ok for s in self.steps)

    def step(self, title: str, request: Any, expected: str, actual: Any, ok: Any) -> bool:
        self.steps.append(Step(title, as_text(request), expected, as_text(actual), bool(ok)))
        return bool(ok)

    def photo(self, picture: bytes, caption: str) -> None:
        self.photos.append({"caption": caption, "png": picture})


def shorten(value: Any, most: int = 160) -> Any:
    """Long strings and lists keep their beginning and say how long they are."""
    if isinstance(value, str) and len(value) > most:
        return f"{value[:40]}… ({len(value):,} ký tự)".replace(",", ".")
    if isinstance(value, dict):
        return {k: shorten(v, most) for k, v in value.items()}
    if isinstance(value, list):
        return [shorten(v, most) for v in value]
    return value


def vnd(amount: int) -> str:
    return f"{amount:,}đ".replace(",", ".")


def as_text(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(shorten(value), ensure_ascii=False)


def case(code: str, name: str, kind: str, level: str, goal: str) -> Callable:
    """Every step is run and recorded even after one has failed; the test fails at the end."""

    def decorate(test: Callable) -> Callable:
        @functools.wraps(test)
        def run(self: Any) -> None:
            self.case = Case(code, name, kind, level, goal)
            RESULTS.append(self.case)
            try:
                test(self)
            except Exception as exc:
                self.case.error = f"{type(exc).__name__}: {exc}"
                raise
            self.assertTrue(self.case.steps)
            failed = [f"{s.title}: expected {s.expected}; got {s.actual[:300]}" for s in self.case.steps if not s.ok]
            self.assertEqual(failed, [], f"{code} {name}")

        return run

    return decorate


# ---------------------------------------------------------------- pictures

_STYLE = """
* { box-sizing: border-box; } body { margin: 0; padding: 28px 32px; width: 1400px; background: #fff; color: #1b1f27;
  font: 15px/1.5 "Segoe UI", Roboto, "Noto Sans", Arial, sans-serif; }
header { display: flex; justify-content: space-between; align-items: flex-start; gap: 24px; }
h1 { margin: 0; font-size: 25px; line-height: 1.3; } .code { color: #5a6272; font-weight: 600; margin: 0 0 2px; }
.result { flex: none; padding: 6px 16px; border-radius: 6px; font-weight: 700; font-size: 17px; white-space: nowrap; }
.pass { background: #dcf3e4; color: #12552e; } .fail { background: #fbdcda; color: #8c1c13; }
.about { margin: 12px 0 16px; } .about b { font-weight: 600; }
table { width: 100%; border-collapse: collapse; table-layout: fixed; } th { text-align: left; background: #eef0f4; font-weight: 600; }
th, td { border: 1px solid #cdd2db; padding: 9px 11px; vertical-align: top; overflow-wrap: anywhere; }
td p { margin: 0 0 6px; font-weight: 600; } pre { margin: 0; white-space: pre-wrap; font: 13px/1.5 Consolas, "DejaVu Sans Mono", monospace; }
footer { margin-top: 14px; color: #5a6272; font-size: 13px; } .center { text-align: center; font-weight: 700; }
"""


def _page(body: str, footer: str) -> str:
    return (
        f'<!DOCTYPE html><html lang="vi"><meta charset="utf-8"><style>{_STYLE}</style>'
        f"<body>{body}<footer>{html.escape(footer)}</footer></body></html>"
    )


def _badge(ok: bool, tag: str = "span") -> str:
    return f'<{tag} class="{"result " if tag == "span" else "center "}{"pass" if ok else "fail"}">{"ĐẠT" if ok else "KHÔNG ĐẠT"}</{tag}>'


def case_html(item: Case, footer: str) -> str:
    rows = "".join(
        f"<tr><td class='center'>{i}</td><td><p>{html.escape(s.title)}</p><pre>{html.escape(s.request)}</pre></td>"
        f"<td>{html.escape(s.expected)}</td><td><pre>{html.escape(s.actual)}</pre></td>{_badge(s.ok, 'td')}</tr>"
        for i, s in enumerate(item.steps, start=1)
    )
    error = f"<p class='about'><b>Lỗi khi chạy:</b> {html.escape(item.error)}</p>" if item.error else ""
    return _page(
        f"<header><div><p class='code'>{item.code}</p><h1>{html.escape(item.name)}</h1></div>{_badge(item.ok)}</header>"
        f"<p class='about'><b>Loại:</b> {html.escape(item.kind)} &nbsp; <b>Mức:</b> {html.escape(item.level)}<br>"
        f"<b>Mục tiêu:</b> {html.escape(item.goal)}</p>{error}"
        "<table><colgroup><col style='width:44px'><col style='width:39%'><col style='width:20%'><col><col style='width:88px'></colgroup>"
        "<tr><th>#</th><th>Tham số gửi đi</th><th>Kết quả mong đợi</th><th>Kết quả chạy thật</th><th>Kết luận</th></tr>"
        f"{rows}</table>",
        footer,
    )


def summary_html(cases: List[Case], footer: str) -> str:
    rows = "".join(
        f"<tr><td class='center'>{c.code}</td><td>{html.escape(c.name)}</td><td>{html.escape(c.kind)}</td>"
        f"<td>{html.escape(c.level)}</td><td class='center'>{sum(s.ok for s in c.steps)}/{len(c.steps)}</td>{_badge(c.ok, 'td')}</tr>"
        for c in cases
    )
    passed = sum(c.ok for c in cases)
    return _page(
        f"<header><h1>Kết quả chạy {len(cases)} test case</h1>"
        f"<span class='result {'pass' if passed == len(cases) else 'fail'}'>{passed}/{len(cases)} ĐẠT</span></header><p class='about'></p>"
        "<table><colgroup><col style='width:90px'><col><col style='width:23%'><col style='width:110px'><col style='width:110px'>"
        "<col style='width:120px'></colgroup><tr><th>Mã</th><th>Test case</th><th>Loại</th><th>Mức</th><th>Bước đạt</th>"
        f"<th>Kết luận</th></tr>{rows}</table>",
        footer,
    )


def table_markdown(cases: List[Case], footer: str) -> str:
    """The test cases as tables that can be copied into a report. Call after the pictures have their names."""

    def cell(text: str) -> str:
        return html.escape(text, quote=False).replace("|", "\\|").replace("\n", "<br>")

    lines = ["# Bảng 20 test case", "", f"{footer}. File này do `python tests/test_cases.py` tạo ra.", ""]
    for c in cases:
        lines += [f"## {c.code}. {c.name}", "", f"- **Loại:** {c.kind}. **Mức:** {c.level}", f"- **Mục tiêu:** {c.goal}",
                  f"- **Kết luận:** {'ĐẠT' if c.ok else 'KHÔNG ĐẠT'} ({sum(s.ok for s in c.steps)}/{len(c.steps)} bước)", "",
                  "| # | Tham số gửi đi | Kết quả mong đợi | Kết quả chạy thật | Kết luận |", "| :-: | :--- | :--- | :--- | :-: |"]
        lines += [f"| {i} | **{cell(s.title)}**<br>{cell(s.request)} | {cell(s.expected)} | {cell(s.actual)} | {'Đạt' if s.ok else 'Không đạt'} |"
                  for i, s in enumerate(c.steps, start=1)]
        lines += ["", f"![{c.code}]({c.code}.png)", ""]
        lines += [line for p in c.photos for line in (f"![{p['caption']}]({p['file']})", f"*{p['caption']}*", "")]
    return "\n".join(lines)


def save(folder: Path, cases: List[Case], environment: str) -> None:
    from tests.browser import Page

    cases = sorted(cases, key=lambda c: (not c.code.startswith("SYS"), c.code))
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.png"):
        if re.match(r"(SYS|ATK)-\d\d|tong-hop", old.name):
            old.unlink()
    footer = f"Chạy lúc {dt.datetime.now():%H:%M:%S %d/%m/%Y} · Python {platform.python_version()} · {environment}"
    with Page(1400, 900) as page:

        def draw(name: str, document: str) -> None:
            page.js(f"document.open(); document.write({json.dumps(document)}); document.close(); document.fonts.ready.then(() => 0)")
            (folder / name).write_bytes(page.photo(whole_page=True))

        page.open("about:blank")
        for item in cases:
            draw(f"{item.code}.png", case_html(item, footer))
            for i, photo in enumerate(item.photos, start=1):
                photo["file"] = f"{item.code}_man-hinh-{i}.png"
                (folder / photo["file"]).write_bytes(photo.pop("png"))
        draw("tong-hop.png", summary_html(cases, footer))
    (folder / "bang-test-case.md").write_text(table_markdown(cases, footer), encoding="utf-8")
    record = [{**asdict(c), "ok": c.ok} for c in cases]
    (folder / "ket-qua.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
