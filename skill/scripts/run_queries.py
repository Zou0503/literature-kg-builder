#!/usr/bin/env python3
"""Run supported queries against a literature knowledge-graph output JSON.

Usage:
    python3 run_queries.py <output.json> <query> [args]

Queries (at least these three must work on any valid output):
  conclusions-for-method <method_label>
      List every conclusion node connected by an edge to a method node whose
      label matches <method_label> (case-insensitive substring), together
      with the edge and both evidence quotes.
  nonmerge-pairs
      List cross-paper entity pairs with identical labels that were judged
      not_merge, with the recorded reason and both evidence quotes.
  edge-info <edge_index>
      Show relation_type, condition, endpoints and evidence of one edge.
      <edge_index> is the 1-based position in the edges array.

Extra convenience query:
  entity <entity_id>
      Show one node with its evidence and incident edges.

Output: JSON on stdout. Exit 0 on success (empty results are valid),
exit 1 on a missing edge/entity, exit 2 on usage/IO errors.
"""

import json
import sys


def norm(text):
    return " ".join(str(text)).lower().split()


def load(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: cannot read output JSON: {exc}", file=sys.stderr)
        sys.exit(2)


def node_view(node):
    return {
        "entity_id": node["entity_id"],
        "label": node["label"],
        "entity_type": node["entity_type"],
        "source_id": node["source_id"],
        "paragraph_id": node["paragraph_id"],
        "evidence_quote": node["evidence_quote"],
    }


def edge_view(edge, by_id):
    return {
        "subject": by_id[edge["subject_id"]]["label"],
        "object": by_id[edge["object_id"]]["label"],
        "relation_type": edge["relation_type"],
        "condition": edge["condition"],
        "source_id": edge["source_id"],
        "paragraph_id": edge["paragraph_id"],
        "evidence_quote": edge["evidence_quote"],
    }


def main(argv):
    if len(argv) < 3:
        print(__doc__.strip())
        return 2
    kg = load(argv[1])
    query, args = argv[2], argv[3:]
    nodes = kg.get("nodes", [])
    edges = kg.get("edges", [])
    by_id = {n["entity_id"]: n for n in nodes}

    if query == "conclusions-for-method":
        if len(args) != 1:
            print("usage: conclusions-for-method <method_label>", file=sys.stderr)
            return 2
        needle = " ".join(norm(args[0]))
        method_ids = {n["entity_id"] for n in nodes
                      if n.get("entity_type") == "method"
                      and needle in " ".join(norm(n.get("label", "")))}
        results = []
        for edge in edges:
            sub, obj = edge["subject_id"], edge["object_id"]
            other = None
            if sub in method_ids and by_id.get(obj, {}).get("entity_type") == "conclusion":
                other = obj
            elif obj in method_ids and by_id.get(sub, {}).get("entity_type") == "conclusion":
                other = sub
            if other:
                results.append({"conclusion": node_view(by_id[other]),
                                "edge": edge_view(edge, by_id)})
        print(json.dumps({"query": query, "method_label": args[0],
                          "count": len(results), "results": results},
                         ensure_ascii=False, indent=2))
        return 0

    if query == "nonmerge-pairs":
        results = []
        for dec in kg.get("merge_decisions", []):
            if dec.get("decision") != "not_merge":
                continue
            a, b = (by_id.get(i) for i in dec["node_ids"])
            if a is None or b is None:
                continue
            if a.get("source_id") == b.get("source_id"):
                continue
            results.append({"node_a": node_view(a), "node_b": node_view(b),
                            "reason": dec.get("reason", "")})
        print(json.dumps({"query": query, "count": len(results),
                          "results": results}, ensure_ascii=False, indent=2))
        return 0

    if query == "edge-info":
        if len(args) != 1 or not args[0].isdigit():
            print("usage: edge-info <1-based edge index>", file=sys.stderr)
            return 2
        idx = int(args[0]) - 1
        if not (0 <= idx < len(edges)):
            print(f"ERROR: edge index {idx + 1} out of range (1..{len(edges)})",
                  file=sys.stderr)
            return 1
        print(json.dumps(edge_view(edges[idx], by_id), ensure_ascii=False, indent=2))
        return 0

    if query == "entity":
        if len(args) != 1:
            print("usage: entity <entity_id>", file=sys.stderr)
            return 2
        node = by_id.get(args[0])
        if node is None:
            print(f"ERROR: entity {args[0]} not found", file=sys.stderr)
            return 1
        incident = [edge_view(e, by_id) for e in edges
                    if args[0] in (e["subject_id"], e["object_id"])]
        print(json.dumps({"node": node_view(node), "incident_edges": incident},
                         ensure_ascii=False, indent=2))
        return 0

    print(f"ERROR: unknown query {query!r}", file=sys.stderr)
    print(__doc__.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
