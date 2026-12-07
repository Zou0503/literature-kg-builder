#!/usr/bin/env python3
"""Validate a literature knowledge-graph output JSON against the skill schema.

Usage:
    python3 validate_kg.py <output.json> [case_input.json]

Checks (structural, always):
  - required top-level fields: case_id, papers, nodes, edges,
    merge_decisions, status, uncertainties
  - every paper has source_id and role (primary/secondary)
  - every node has entity_id, label, entity_type, source_id, paragraph_id,
    evidence_quote; entity_id unique; source_id must reference a declared paper
  - every edge has subject_id, object_id, relation_type, source_id,
    paragraph_id, evidence_quote, condition; endpoints must exist
  - every merge_decision has node_ids (exactly 2), decision
    (merge|not_merge), and a non-empty reason
  - merge coverage: every pair of nodes from DIFFERENT papers whose labels
    are identical after normalization MUST appear in some merge_decision;
    pairs with SIMILAR labels (acronym/full-name, token subset) raise a
    warning when undecided

Checks (evidence, only when case_input.json is given):
  - case input format: {"papers": [{"source_id": ..., "paragraphs":
    [{"paragraph_id": ..., "text": ...}]}]}
  - every node/edge evidence_quote must be a verbatim substring of the text
    of its own (source_id, paragraph_id) paragraph; comparison applies NFKC
    normalization, hyphen line-break rejoining and whitespace collapsing to
    both sides, so quotes must still be verbatim in the original text apart
    from these extraction-artifact differences

Exit code: 0 when valid, 1 on any error, 2 on usage/IO errors.
"""

import json
import re
import sys
import unicodedata
from itertools import combinations

CORE_NODE_TYPES = {"method", "material", "metric", "conclusion"}
CORE_REL_TYPES = {"uses", "compares_with", "supports", "contradicts"}
VALID_STATUS = {"ok", "partial", "无法判断"}

NODE_REQUIRED = ["entity_id", "label", "entity_type", "source_id",
                 "paragraph_id", "evidence_quote"]
EDGE_REQUIRED = ["subject_id", "object_id", "relation_type", "source_id",
                 "paragraph_id", "evidence_quote", "condition"]
TOP_REQUIRED = ["case_id", "papers", "nodes", "edges", "merge_decisions",
                "status", "uncertainties"]


def norm(text):
    """Normalize for evidence comparison: NFKC (unifies µ/μ, full-width
    forms), rejoin hyphen line-breaks, collapse whitespace. Applied to BOTH
    quote and paragraph text so extraction-pipeline differences (pdftotext
    vs pdftohtml) do not cause false mismatches."""
    text = unicodedata.normalize("NFKC", str(text))
    text = re.sub(r"(\w)-\s+(\w)", r"\1\2", text)
    return re.sub(r"\s+", " ", text).strip().lower()


STOPWORDS = {"a", "an", "the", "of", "for", "and", "or", "in", "on", "with",
             "to", "based", "using", "by"}


def is_abbrev_of(short, long):
    """short looks like an acronym of long, e.g. 'ULM' vs
    'ultrasound localization microscopy', or short appears in parentheses
    inside long, e.g. 'DICE' in 'dice similarity coefficient (DICE)'."""
    s = short.strip().strip("()")
    if not (2 <= len(s) <= 12) or not s.isupper():
        return False
    if f"({s})" in long or f"({s.lower()})" in long.lower():
        return True
    initials = "".join(w[0] for w in re.findall(r"[a-z]+", long.lower())
                       if w not in STOPWORDS)
    return s.lower() in initials


def similar_labels(a, b):
    """Heuristic cross-paper similarity beyond exact match. Used only to
    WARN about pairs that may need an explicit merge decision."""
    ta = [t for t in re.findall(r"[a-z0-9]+", a) if t not in STOPWORDS]
    tb = [t for t in re.findall(r"[a-z0-9]+", b) if t not in STOPWORDS]
    if not ta or not tb:
        return False
    if set(ta) <= set(tb) or set(tb) <= set(ta):
        return True
    return is_abbrev_of(a, b) or is_abbrev_of(b, a)


def fail_usage():
    print(__doc__.strip())
    sys.exit(2)


def main(argv):
    if len(argv) not in (2, 3):
        fail_usage()
    try:
        with open(argv[1], encoding="utf-8") as fh:
            kg = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: cannot read output JSON: {exc}")
        return 2

    case = None
    if len(argv) == 3:
        try:
            with open(argv[2], encoding="utf-8") as fh:
                case = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            print(f"ERROR: cannot read case input JSON: {exc}")
            return 2

    errors = []
    warnings = []

    # --- top level -------------------------------------------------------
    for field in TOP_REQUIRED:
        if field not in kg:
            errors.append(f"missing top-level field: {field}")
    if errors:
        report(errors, warnings)
        return 1

    if kg["status"] not in VALID_STATUS:
        warnings.append(f"status {kg['status']!r} not in {sorted(VALID_STATUS)}")

    # --- papers ----------------------------------------------------------
    paper_ids = set()
    for i, paper in enumerate(kg["papers"]):
        sid = paper.get("source_id")
        if not sid:
            errors.append(f"papers[{i}] missing source_id")
            continue
        if sid in paper_ids:
            errors.append(f"duplicate paper source_id: {sid}")
        paper_ids.add(sid)
        if paper.get("role") not in ("primary", "secondary"):
            errors.append(f"paper {sid}: role must be primary|secondary")

    # --- nodes -----------------------------------------------------------
    node_ids = set()
    nodes = kg["nodes"]
    for i, node in enumerate(nodes):
        tag = f"nodes[{i}] ({node.get('entity_id', '?')})"
        for field in NODE_REQUIRED:
            if field not in node or node[field] in (None, ""):
                errors.append(f"{tag}: missing/empty field {field}")
        nid = node.get("entity_id")
        if nid:
            if nid in node_ids:
                errors.append(f"duplicate entity_id: {nid}")
            node_ids.add(nid)
        if node.get("source_id") and node["source_id"] not in paper_ids:
            errors.append(f"{tag}: source_id {node['source_id']} not declared in papers")
        if node.get("entity_type") and node["entity_type"] not in CORE_NODE_TYPES:
            warnings.append(f"{tag}: entity_type {node['entity_type']} outside core set "
                            f"{sorted(CORE_NODE_TYPES)} (allowed, confirm intended)")

    # --- edges -----------------------------------------------------------
    edges = kg["edges"]
    for i, edge in enumerate(edges):
        tag = f"edges[{i}]"
        for field in EDGE_REQUIRED:
            if field not in edge or edge[field] in (None, ""):
                errors.append(f"{tag}: missing/empty field {field}")
        for ep in ("subject_id", "object_id"):
            if edge.get(ep) and edge[ep] not in node_ids:
                errors.append(f"{tag}: {ep} {edge[ep]} not found among nodes")
        if edge.get("relation_type") and edge["relation_type"] not in CORE_REL_TYPES:
            warnings.append(f"{tag}: relation_type {edge['relation_type']} outside core set "
                            f"{sorted(CORE_REL_TYPES)} (allowed, confirm intended)")
        if edge.get("source_id") and edge["source_id"] not in paper_ids:
            errors.append(f"{tag}: source_id {edge['source_id']} not declared in papers")

    # --- merge decisions -------------------------------------------------
    decided_pairs = set()
    for i, dec in enumerate(kg["merge_decisions"]):
        tag = f"merge_decisions[{i}]"
        ids = dec.get("node_ids")
        if not isinstance(ids, list) or len(ids) != 2:
            errors.append(f"{tag}: node_ids must be a list of exactly 2 entity_ids")
            continue
        for nid in ids:
            if nid not in node_ids:
                errors.append(f"{tag}: entity_id {nid} not found among nodes")
        if dec.get("decision") not in ("merge", "not_merge"):
            errors.append(f"{tag}: decision must be merge|not_merge")
        if not dec.get("reason"):
            errors.append(f"{tag}: missing/empty reason")
        decided_pairs.add(frozenset(ids))

    # merge coverage: same-label cross-paper pairs must all be decided;
    # similar labels (abbreviation / token subset) must at least be warned
    for a, b in combinations(nodes, 2):
        if a.get("source_id") == b.get("source_id"):
            continue
        na, nb = norm(a.get("label", "")), norm(b.get("label", ""))
        if not na or not nb:
            continue
        pair = frozenset((a.get("entity_id"), b.get("entity_id")))
        if na == nb:
            if pair not in decided_pairs:
                errors.append(
                    f"merge coverage: same-label cross-paper pair "
                    f"({a.get('entity_id')}, {b.get('entity_id')}) label "
                    f"{a.get('label')!r} has no merge_decision")
        elif similar_labels(na, nb) and pair not in decided_pairs:
            warnings.append(
                f"merge coverage: SIMILAR cross-paper pair "
                f"({a.get('entity_id')} {a.get('label')!r}, "
                f"{b.get('entity_id')} {b.get('label')!r}) has no merge_decision; "
                f"add one or confirm labels are genuinely different objects")

    # --- evidence verbatim check -----------------------------------------
    if case is not None:
        para_text = {}
        for paper in case.get("papers", []):
            for para in paper.get("paragraphs", []):
                para_text[(paper.get("source_id"), para.get("paragraph_id"))] = para.get("text", "")

        def check_quote(owner, item):
            key = (item.get("source_id"), item.get("paragraph_id"))
            if key not in para_text:
                errors.append(f"{owner}: paragraph {key} not found in case input")
                return
            quote = norm(item.get("evidence_quote", ""))
            if quote and quote not in norm(para_text[key]):
                errors.append(f"{owner}: evidence_quote is NOT a verbatim substring of "
                              f"paragraph {key[1]} in {key[0]}")

        for i, node in enumerate(nodes):
            check_quote(f"nodes[{i}] ({node.get('entity_id', '?')})", node)
        for i, edge in enumerate(edges):
            check_quote(f"edges[{i}]", edge)

    report(errors, warnings)
    return 1 if errors else 0


def report(errors, warnings):
    for w in warnings:
        print(f"WARNING: {w}")
    if errors:
        for e in errors:
            print(f"ERROR: {e}")
        print(f"FAILED: {len(errors)} error(s), {len(warnings)} warning(s)")
    else:
        print(f"OK: validation passed ({len(warnings)} warning(s))")


if __name__ == "__main__":
    sys.exit(main(sys.argv))
