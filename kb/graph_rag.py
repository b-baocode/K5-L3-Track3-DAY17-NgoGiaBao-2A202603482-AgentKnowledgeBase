"""Part 6 — GraphRAG: answer by walking the knowledge graph, not by ranking chunks.

    seeds     entities/symbols named in the question  +  pages BM25 likes best
    expand    breadth-first walk up to `hops`, skipping structural edges and hub nodes
    textualize  typed facts  "head -[REL]-> tail  (source; evidence)"  + best chunk per reached page

Global/community summaries (Edge et al., 2024) are a stretch goal; this is the *local* variant.

    python -m kb.graph_rag "Can I use the 3D view together with map mode?"
    python -m kb.graph_rag --related "map mode"
"""
from __future__ import annotations

import argparse
import re
from collections import Counter, deque
from functools import lru_cache

from . import llm
from .flat_rag import generate
from .graph_build import ENTITY_TYPES, canon, load
from .retriever import get_retriever, tokenize

SKIP_RELATIONS = {"IN_SECTION", "NEXT", "MEMBER_OF"}   # structural: they connect everything to everything
HUB_DEGREE = 40                                        # do not expand *through* nodes busier than this
MAX_FACTS = 40
MAX_PAGES = 6


@lru_cache(maxsize=1)
def graph():
    return load()


def _label(g, n: str) -> str:
    return g.nodes[n].get("label", n)


# --------------------------------------------------------------------------- seeds
def seeds(question: str, g=None, k_pages: int = 3) -> list[str]:
    """Return seed node ids for the question, most specific first, no duplicates:
1. every Symbol / Entity node whose canonical label occurs in the question
         (match whole words; for single-word labels require length >= 4 to avoid noise),
2. the pages of the top-`k_pages` BM25 chunks for the question ("page:<slug>").
    """
    g = g or graph()
    # Not canon(): it strips a trailing "(...)", which would cut a question that ends with ")".
    q_canon = re.sub(r"\s+", " ", re.sub(r"[`'\"]", "", question)).strip().lower()
    allowed_types = {"Symbol"} | set(ENTITY_TYPES)

    candidates: list[tuple[str, str]] = []
    for node_id, attrs in g.nodes(data=True):
        if attrs.get("type") not in allowed_types:
            continue
        lbl = attrs.get("label", "")
        c_lbl = canon(lbl)
        if not c_lbl:
            continue
        if " " not in c_lbl and len(c_lbl) < 4:
            continue
        pattern = rf"(?<![a-z0-9_]){re.escape(c_lbl)}(?![a-z0-9_])"
        if re.search(pattern, q_canon):
            candidates.append((node_id, c_lbl))

    candidates.sort(key=lambda item: (-len(item[1]), item[0]))

    ordered_seeds: list[str] = []
    seen: set[str] = set()

    for node_id, _ in candidates:
        if node_id in g and node_id not in seen:
            seen.add(node_id)
            ordered_seeds.append(node_id)

    for hit in get_retriever().search(question, k_pages):
        page_node = f"page:{hit['slug']}"
        if page_node in g and page_node not in seen:
            seen.add(page_node)
            ordered_seeds.append(page_node)

    return ordered_seeds


# --------------------------------------------------------------------------- expand
def expand(g, start: list[str], hops: int = 2) -> tuple[set[str], list[tuple]]:
    """Breadth-first walk from the seeds over edges in BOTH directions (g.out_edges and
    g.in_edges), up to `hops` steps. Ignore edges whose relation is in SKIP_RELATIONS.
    A node with total degree > HUB_DEGREE may be reached but is not expanded further
    (seeds are always expanded). Returns (visited nodes, list of traversed edges as
    (u, v, data) tuples, each edge once)."""
    visited: set[str] = set()
    seed_set: set[str] = set()
    queue: deque[tuple[str, int]] = deque()

    for s in start:
        if s in g and s not in visited:
            visited.add(s)
            seed_set.add(s)
            queue.append((s, 0))

    seen_edges: set[tuple] = set()
    traversed: list[tuple] = []

    while queue:
        curr, depth = queue.popleft()
        if depth >= hops:
            continue
        if curr not in seed_set and g.degree(curr) > HUB_DEGREE:
            continue

        incident = list(g.out_edges(curr, keys=True, data=True)) + list(
            g.in_edges(curr, keys=True, data=True)
        )
        for u, v, key, data in incident:
            if data.get("relation") in SKIP_RELATIONS:
                continue
            edge_key = (u, v, key)
            if edge_key not in seen_edges:
                seen_edges.add(edge_key)
                traversed.append((u, v, data))
            for nxt in (u, v):
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append((nxt, depth + 1))

    return visited, traversed


# --------------------------------------------------------------------------- textualize
def _edge_score(d: dict, question_tokens: set[str], g, u, v) -> float:
    """Prefer semantic (llm) edges and edges whose endpoints share words with the question."""
    words = set(tokenize(_label(g, u) + " " + _label(g, v)))
    return {"llm": 3.0, "derived": 1.0}.get(d.get("layer"), 0.5) + len(words & question_tokens)


def textualize(g, question: str, nodes: set[str], edges: list[tuple]) -> tuple[str, list[str]]:
    """Turn the subgraph into LLM context. Returns (context text, page slugs used).

- Facts: keep llm-layer and RELATED/LINKS_TO/MENTIONS edges, rank them with _edge_score,
      keep the top MAX_FACTS, one line each:
          Chart.layout -[REQUIRES]-> chart.load   [graph-nexus-api-chart-layout] "evidence..."
      (llm edges carry an evidence quote; other edges just the source slug).
- Passages: for the reached pages (page:<slug> nodes), rank them by how many kept facts
      cite them, keep MAX_PAGES, and add the best BM25 chunk *from that page* for the question.
      Format passages as "[slug] text" so generate() can cite them.
    """
    q_tokens_list = tokenize(question)
    q_tokens_set = set(q_tokens_list)
    allowed_relations = {"RELATED", "LINKS_TO", "MENTIONS"}

    filtered_edges: list[tuple] = []
    for u, v, d in edges:
        if d.get("layer") == "llm" or d.get("relation") in allowed_relations:
            filtered_edges.append((u, v, d))

    ranked_edges = sorted(
        filtered_edges,
        key=lambda item: -_edge_score(item[2], q_tokens_set, g, item[0], item[1]),
    )[:MAX_FACTS]

    fact_lines: list[str] = []
    fact_page_counts: Counter[str] = Counter()
    seen_page_order: list[str] = []

    def _record_page_slug(slug: str) -> None:
        if slug and f"page:{slug}" in nodes and f"page:{slug}" in g:
            fact_page_counts[slug] += 1
            if slug not in seen_page_order:
                seen_page_order.append(slug)

    for u, v, d in ranked_edges:
        rel = d.get("relation", "")
        head_lbl = _label(g, u)
        tail_lbl = _label(g, v)
        layer = d.get("layer", "")

        if rel == "RELATED":
            s_u = u.removeprefix("page:") if isinstance(u, str) and u.startswith("page:") else ""
            s_v = v.removeprefix("page:") if isinstance(v, str) and v.startswith("page:") else ""
            slug_tags = "".join(f"[{s}]" for s in (s_u, s_v) if s)
            fact_lines.append(f"{head_lbl} -[{rel}]-> {tail_lbl}  {slug_tags}".rstrip())
            for s in dict.fromkeys(x for x in (s_u, s_v) if x):
                _record_page_slug(s)
        else:
            src = str(d.get("source", "")).strip()
            src_tag = f"[{src}]" if src else ""
            if layer == "llm":
                ev = str(d.get("evidence", "")).strip()
                if ev:
                    fact_lines.append(f'{head_lbl} -[{rel}]-> {tail_lbl}  {src_tag} "{ev}"'.strip())
                else:
                    fact_lines.append(f"{head_lbl} -[{rel}]-> {tail_lbl}  {src_tag}".strip())
            else:
                fact_lines.append(f"{head_lbl} -[{rel}]-> {tail_lbl}  {src_tag}".strip())
            if src:
                _record_page_slug(src)

    reached_page_slugs: list[str] = []
    for n in nodes:
        if isinstance(n, str) and n.startswith("page:") and n in g:
            slug = n.removeprefix("page:")
            if slug not in reached_page_slugs:
                reached_page_slugs.append(slug)

    ranked_pages = sorted(
        reached_page_slugs,
        key=lambda s: (-fact_page_counts[s], seen_page_order.index(s) if s in seen_page_order else len(seen_page_order), s),
    )[:MAX_PAGES]

    retriever = get_retriever()
    all_scores = retriever.bm25.scores(q_tokens_list)
    best_chunk_by_slug: dict[str, tuple[float, dict]] = {}
    for idx, chunk in enumerate(retriever.chunks):
        c_slug = chunk.get("slug", "")
        if c_slug in ranked_pages:
            sc = all_scores[idx]
            prev = best_chunk_by_slug.get(c_slug)
            if prev is None or sc > prev[0]:
                best_chunk_by_slug[c_slug] = (sc, chunk)

    passage_lines: list[str] = []
    used_pages: list[str] = []
    for slug in ranked_pages:
        found = best_chunk_by_slug.get(slug)
        if found is None:
            continue
        _, best_chunk = found
        passage_lines.append(f"[{slug}] {best_chunk['text']}")
        used_pages.append(slug)

    sections: list[str] = []
    if fact_lines:
        sections.append("Facts:\n" + "\n".join(fact_lines))
    if passage_lines:
        sections.append("Passages:\n" + "\n\n".join(passage_lines))

    return "\n\n".join(sections), used_pages


# --------------------------------------------------------------------------- answer
def answer(question: str, hops: int = 2, hybrid: bool = False) -> dict:
    """GraphRAG answer. hybrid=True also appends the flat-RAG top-4 chunks (graph + text)."""
    g = graph()
    start = seeds(question, g)
    nodes, edges = expand(g, start, hops)
    context, pages = textualize(g, question, nodes, edges)
    if hybrid:
        extra = [c for c in get_retriever().search(question, 4) if c["slug"] not in pages]
        context += "\n\n" + "\n\n".join(f"[{c['slug']}] {c['text']}" for c in extra)
        pages += list(dict.fromkeys(c["slug"] for c in extra))
    return {"answer": generate(question, context), "pages": pages, "seeds": start[:10],
            "subgraph": {"nodes": len(nodes), "edges": len(edges)},
            "context_tokens": llm.approx_tokens(context)}


def related(entity: str, g=None) -> list[str]:
    """Every semantic (llm-layer) edge touching an entity, for exploration in class."""
    g = g or graph()
    key = canon(entity)
    nodes = [n for n, d in g.nodes(data=True) if canon(d.get("label", "")) == key]
    out = []
    for n in nodes:
        for u, v, d in list(g.out_edges(n, data=True)) + list(g.in_edges(n, data=True)):
            if d.get("layer") == "llm":
                out.append(f"{_label(g, u)} -[{d['relation']}]-> {_label(g, v)}  [{d['source']}]")
    return sorted(set(out))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="*")
    ap.add_argument("--related")
    ap.add_argument("--hybrid", action="store_true")
    args = ap.parse_args()
    if args.related:
        print("\n".join(related(args.related)) or "(no semantic edges: did you build with the LLM layer?)")
    else:
        q = " ".join(args.question) or "Can I use the 3D view together with map mode?"
        out = answer(q, hybrid=args.hybrid)
        print(out["answer"], "\n\npages:", ", ".join(out["pages"]))
        print("seeds:", out["seeds"], "| subgraph:", out["subgraph"])