#!/usr/bin/env python3
"""Convert a paper PDF into the case-input paragraph JSON expected by this skill.

Only for preparing practice/test material: the real competition input is
JATS with organizer-assigned paragraph IDs. IDs produced here are synthetic
anchors in JATS style (p-001 for front matter, sec-N-p-M inside sections).
They are NOT PDF page numbers and must never be described as such.

Method: pdftohtml -xml gives per-fragment coordinates; fragments are split
into columns at the page gutter, merged into physical lines by baseline,
grouped into paragraphs by first-line indentation; hyphenation across line
breaks is rejoined. Section headings (IEEE "I. INTRODUCTION" style, also
matches plain "1. Introduction" after lowercasing check) reset the sec-N
counter. Blocks that are mostly non-alphanumeric (equations, table debris)
are dropped.

Usage:
    python3 pdf_to_paragraphs.py <paper.pdf> <case_id> <source_id> <role> [out.json]

Exit 0 on success, 2 on usage/IO errors.
"""

import json
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter

DROP_LINE = re.compile(
    r"^(Authorized licensed use.*|"
    r"(LIU et al\..* \d{4}|\d{4} IEEE TRANSACTIONS ON.*)|"
    r"0278-0062.*|See https://\S*$|\d{3,5})$")

ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6,
         "VII": 7, "VIII": 8, "IX": 9, "X": 10}
SEC_PAT = re.compile(r"^([IVX]+)\.\s+[A-Z](?:[A-Z ]| [A-Z]){2,}")
STOP_PAT = re.compile(r"^(R EFERENCES|REFERENCES)\b")


def load_pages(pdf_path):
    with tempfile.TemporaryDirectory() as td:
        base = f"{td}/out"
        subprocess.run(["pdftohtml", "-xml", "-i", pdf_path, base],
                       capture_output=True, check=True)
        root = ET.parse(base + ".xml").getroot()
    pages = []
    for page in root.findall("page"):
        specs = {fs.get("id"): int(fs.get("size")) for fs in page.findall("fontspec")}
        frags = []
        for t in page.findall("text"):
            txt = re.sub(r"\s+", " ", "".join(t.itertext()).strip())
            if not txt:
                continue
            frags.append({"top": int(t.get("top")), "left": int(t.get("left")),
                          "width": int(t.get("width")),
                          "size": specs.get(t.get("font"), 0), "text": txt})
        pages.append({"height": int(page.get("height")),
                      "width": int(page.get("width")), "frags": frags})
    return pages


def find_gutter(frags, page_w):
    lo, hi = int(page_w * 0.38), int(page_w * 0.62)
    best_x, best_n = None, None
    for x in range(lo, hi, 4):
        n = sum(1 for f in frags if f["left"] < x < f["left"] + f["width"])
        if best_n is None or n < best_n:
            best_x, best_n = x, n
    right = [f for f in frags if f["left"] >= best_x]
    return best_x if len(right) >= 0.1 * len(frags) else None


def merge_lines(frags):
    frags = sorted(frags, key=lambda f: (f["top"], f["left"]))
    lines = []
    for f in frags:
        if lines and abs(f["top"] - lines[-1]["top"]) <= 4:
            lines[-1]["frags"].append(f)
        else:
            lines.append({"top": f["top"], "frags": [f]})
    out = []
    for ln in lines:
        fs = sorted(ln["frags"], key=lambda f: f["left"])
        text = re.sub(r"\s+", " ", " ".join(f["text"] for f in fs)).strip()
        if text and not DROP_LINE.match(text):
            out.append({"top": ln["top"], "left": fs[0]["left"], "text": text})
    return out


def page_stream(pages):
    """Body lines in reading order across pages, with column base offset."""
    cnt = Counter()
    for p in pages:
        for f in p["frags"]:
            cnt[f["size"]] += len(f["text"])
    bsz = cnt.most_common(1)[0][0]
    stream = []
    for p in pages:
        body = [f for f in p["frags"]
                if f["size"] >= bsz - 2 and 55 < f["top"] < p["height"] - 55]
        if not body:
            continue
        gutter = find_gutter(body, p["width"])
        columns = [[f for f in body if gutter is None or f["left"] < gutter],
                   [f for f in body if gutter is not None and f["left"] >= gutter]]
        for col in columns:
            merged = merge_lines(col)
            if not merged:
                continue
            base = Counter(ln["left"] // 4 for ln in merged).most_common(1)[0][0] * 4
            for ln in merged:
                ln["col_base"] = base
                stream.append(ln)
    return stream


def clean(text):
    text = re.sub(r"(\w)- (\w)", r"\1\2", text)
    return re.sub(r"\s+", " ", text).strip()


def main(argv):
    if len(argv) not in (5, 6):
        print(__doc__.strip())
        return 2
    pdf_path, case_id, source_id, role = argv[1:5]
    out_path = argv[5] if len(argv) == 6 else None
    if role not in ("primary", "secondary"):
        print("ERROR: role must be primary|secondary", file=sys.stderr)
        return 2

    stream = page_stream(load_pages(pdf_path))

    paragraphs = []
    sec_no, counters = None, {}
    buf = []

    def flush():
        nonlocal buf
        if not buf:
            return
        text = clean(" ".join(l["text"] for l in buf))
        buf = []
        alnum = sum(c.isalnum() for c in text)
        if len(text) < 60 or alnum < 0.5 * len(text):
            return  # equation/table debris, too short to anchor
        if sec_no is None:
            counters["abs"] = counters.get("abs", 0) + 1
            pid = f"p-{counters['abs']:03d}"
        else:
            counters[sec_no] = counters.get(sec_no, 0) + 1
            pid = f"sec-{sec_no}-p-{counters[sec_no]}"
        paragraphs.append({"paragraph_id": pid, "text": text})

    for ln in stream:
        if STOP_PAT.match(ln["text"]):
            break
        m = SEC_PAT.match(ln["text"])
        if m and m.group(1) in ROMAN:
            flush()
            sec_no = ROMAN[m.group(1)]
            continue
        if ln["left"] > ln["col_base"] + 8:
            flush()
        buf.append(ln)
    flush()

    case = {"case_id": case_id,
            "papers": [{"source_id": source_id, "role": role,
                        "metadata": {}, "paragraphs": paragraphs}]}
    payload = json.dumps(case, ensure_ascii=False, indent=2)
    if out_path:
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(payload + "\n")
        print(f"wrote {len(paragraphs)} paragraphs to {out_path}")
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
