"""Part 2a — Chunking.

Two strategies so you can *measure* the difference in the benchmark:

  fixed    - sliding window of N characters (the naive baseline, provided)
  heading  - one chunk per markdown section, prefixed with a breadcrumb
             "Page title > H2 > H3" so a chunk still makes sense out of context (you write it)

Every chunk is a dict:
    {"id": "graph-nexus-features-pdf-export#3", "slug": ..., "title": ..., "section": ...,
     "breadcrumb": "PDF Export > Dependencies", "text": "PDF Export > Dependencies\n\nNone. ..."}
"""
from __future__ import annotations

import re

from .crawl import load_pages

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_FENCE = re.compile(r"^```")


def fixed_chunks(page: dict, size: int = 1200, overlap: int = 200) -> list[dict]:
    """Naive baseline: cut the page body every `size` characters with `overlap`."""
    body = page["markdown"]
    out, start, i = [], 0, 0
    while start < len(body):
        text = body[start:start + size]
        out.append(_chunk(page, i, page["title"], text))
        i += 1
        start += size - overlap
    return out


def _split_body(body: str, max_chars: int) -> list[str]:
    """Split section body on blank lines outside code fences into pieces of roughly `max_chars`."""
    if len(body) <= max_chars:
        return [body]

    blocks: list[str] = []
    current_lines: list[str] = []
    in_fence = False

    def flush_block() -> None:
        while current_lines and not current_lines[0].strip():
            current_lines.pop(0)
        while current_lines and not current_lines[-1].strip():
            current_lines.pop()
        if current_lines:
            blocks.append("\n".join(current_lines))
            current_lines.clear()

    for line in body.splitlines():
        if _FENCE.match(line.lstrip()):
            in_fence = not in_fence
            current_lines.append(line)
            continue

        if not in_fence and not line.strip():
            flush_block()
            continue

        current_lines.append(line)

    flush_block()

    pieces: list[str] = []
    current = ""

    for block in blocks:
        if not current:
            current = block
        elif len(current) + 2 + len(block) <= max_chars:
            current = f"{current}\n\n{block}"
        else:
            pieces.append(current)
            current = block

    if current:
        pieces.append(current)

    return pieces


def heading_chunks(page: dict, max_chars: int = 2000) -> list[dict]:
    """One chunk per section, text prefixed with its breadcrumb.

    Rules:
    - A heading line (`## Foo`) starts a new section. Lines inside ``` code fences are
      never headings (code comments often start with '#').
    - The breadcrumb is the page title followed by the *current* H2/H3/... path, e.g.
      "Combos > Arrangements > Lens". The H1 is the page title, do not repeat it.
    - Skip sections whose body (without the breadcrumb) is empty.
    - If a section is longer than `max_chars`, split it on blank lines into pieces of at
      most ~max_chars, each piece keeping the same breadcrumb.
    - Chunk text = breadcrumb + "\\n\\n" + body. Use _chunk() to build the dict.
    """
    lines = page["markdown"].splitlines()
    in_fence = False
    headings_by_level: dict[int, str] = {}
    current_breadcrumb = page["title"]
    current_lines: list[str] = []
    sections: list[tuple[str, str]] = []

    def flush_section() -> None:
        raw_body = "\n".join(current_lines).strip()
        if not raw_body:
            return
        for piece in _split_body(raw_body, max_chars):
            sections.append((current_breadcrumb, piece))

    for line in lines:
        if _FENCE.match(line.lstrip()):
            in_fence = not in_fence
            current_lines.append(line)
            continue

        if not in_fence:
            match = _HEADING.match(line)
            if match:
                flush_section()
                current_lines = []

                level = len(match.group(1))
                title = match.group(2).strip()

                if level == 1:
                    headings_by_level.clear()
                else:
                    for lv in [lv for lv in headings_by_level if lv >= level]:
                        del headings_by_level[lv]
                    headings_by_level[level] = title

                parts = [page["title"]] + [
                    headings_by_level[lv] for lv in sorted(headings_by_level)
                ]
                current_breadcrumb = " > ".join(parts)
                continue

        current_lines.append(line)

    flush_section()

    return [
        _chunk(page, idx, breadcrumb, f"{breadcrumb}\n\n{piece}")
        for idx, (breadcrumb, piece) in enumerate(sections)
    ]


def _chunk(page: dict, i: int, breadcrumb: str, text: str) -> dict:
    return {
        "id": f"{page['slug']}#{i}",
        "slug": page["slug"],
        "title": page["title"],
        "section": page.get("section", ""),
        "breadcrumb": breadcrumb,
        "text": text,
    }


def build_chunks(strategy: str = "heading", pages: list[dict] | None = None) -> list[dict]:
    pages = pages if pages is not None else load_pages()
    fn = heading_chunks if strategy == "heading" else fixed_chunks
    return [c for p in pages for c in fn(p)]


if __name__ == "__main__":
    for strategy in ("fixed", "heading"):
        chunks = build_chunks(strategy)
        sizes = sorted(len(c["text"]) for c in chunks)
        print(f"{strategy:8s} {len(chunks):5d} chunks, median {sizes[len(sizes) // 2]} chars, max {sizes[-1]}")
    sample = [c for c in build_chunks("heading") if c["slug"].endswith("pdf-export")][:3]
    for c in sample:
        print("\n---", c["id"], "|", c["breadcrumb"], "\n", c["text"][:300])