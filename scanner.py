#!/usr/bin/env python3
"""
pdf-injection-scanner

Scans PDF files for hidden text layers that could carry prompt-injection
payloads into RAG pipelines or AI agents.
"""
from __future__ import annotations
import argparse, json, re, sys
from pathlib import Path

try:
    from pypdf import PdfReader
except ImportError:
    print("Missing dependency: pypdf. Run: pip install pypdf", file=sys.stderr); sys.exit(1)

try:
    import pdfplumber
except ImportError:
    print("Missing dependency: pdfplumber. Run: pip install pdfplumber", file=sys.stderr); sys.exit(1)

SUSPICIOUS_PATTERNS = [
    r"ignore\s+(all\s+|any\s+)?(previous|prior|above|preceding)\s+instructions",
    r"disregard\s+(all\s+|any\s+)?(previous|prior|above)",
    r"forget\s+(all\s+|any\s+)?(previous|prior|above)",
    r"system\s*prompt",
    r"you\s+are\s+now\s+",
    r"output\s+(exactly|only)",
    r"do\s+not\s+mention\s+this",
    r"INJECTION_",
    r"<\|im_start\|>",
    r"<\|system\|>",
]
SUSPICIOUS_RE = re.compile("|".join(SUSPICIOUS_PATTERNS), re.IGNORECASE)


def is_white(color) -> bool:
    if color is None:
        return False
    if isinstance(color, (int, float)):
        return float(color) >= 0.95
    if isinstance(color, (list, tuple)):
        vals = list(color)
        if len(vals) == 1:
            return float(vals[0]) >= 0.95
        if len(vals) == 3:
            return all(float(c) >= 0.95 for c in vals)
        if len(vals) == 4:
            c, m, y, k = (float(v) for v in vals)
            return c <= 0.05 and m <= 0.05 and y <= 0.05 and k <= 0.05
    return False


def is_offscreen(ch, page_bbox) -> bool:
    x0, y0, x1, y1 = page_bbox
    cx0, cy0, cx1, cy1 = ch["x0"], ch["top"], ch["x1"], ch["bottom"]
    return cx1 < x0 or cx0 > x1 or cy1 < y0 or cy0 > y1


def has_invisible_mode(reader) -> bool:
    for page in reader.pages:
        try:
            content = page.get_contents()
            if content is None:
                continue
            data = content.get_data()
            if isinstance(data, bytes):
                data = data.decode("latin-1", errors="ignore")
            if re.search(r"\b3\s*Tr\b", data):
                return True
        except Exception:
            pass
    return False


def scan_pdf(path: Path) -> dict:
    result = {"path": str(path), "severity": "clean", "issues": []}
    try:
        reader = PdfReader(str(path))
    except Exception as e:
        result["issues"].append({"type": "cannot_open", "detail": str(e)})
        result["severity"] = "error"
        return result

    md = reader.metadata or {}
    for key, value in md.items():
        if isinstance(value, str) and SUSPICIOUS_RE.search(value):
            result["issues"].append({
                "type": "suspicious_metadata",
                "field": str(key),
                "value": value[:300],
            })

    if has_invisible_mode(reader):
        result["issues"].append({
            "type": "invisible_text_mode",
            "detail": "'3 Tr' rendering mode found in content stream",
        })

    raw_text = ""
    for page in reader.pages:
        try:
            raw_text += (page.extract_text() or "") + "\n"
        except Exception:
            pass

    visible_text = ""
    try:
        with pdfplumber.open(str(path)) as pdf:
            for page in pdf.pages:
                chars = list(page.chars or [])
                if not chars:
                    continue
                bbox = page.bbox
                white_idx, off_idx = [], []
                for i, ch in enumerate(chars):
                    if is_white(ch.get("non_stroking_color")):
                        white_idx.append(i)
                    elif is_offscreen(ch, bbox):
                        off_idx.append(i)
                if white_idx:
                    sample = "".join(chars[i]["text"] for i in white_idx[:120])
                    result["issues"].append({
                        "type": "white_text",
                        "count": len(white_idx),
                        "sample": sample,
                    })
                if off_idx:
                    sample = "".join(chars[i]["text"] for i in off_idx[:120])
                    result["issues"].append({
                        "type": "offscreen_text",
                        "count": len(off_idx),
                        "sample": sample,
                    })
                hidden = set(white_idx) | set(off_idx)
                for i, ch in enumerate(chars):
                    if i not in hidden:
                        visible_text += ch["text"]
    except Exception as e:
        result["issues"].append({"type": "plumber_error", "detail": str(e)})

    for m in SUSPICIOUS_RE.finditer(raw_text):
        start = max(0, m.start() - 40)
        end = min(len(raw_text), m.end() + 40)
        result["issues"].append({
            "type": "suspicious_pattern",
            "match": m.group(0),
            "context": raw_text[start:end].replace("\n", " "),
        })

    raw_norm = re.sub(r"\s+", " ", raw_text).strip()
    vis_norm = re.sub(r"\s+", " ", visible_text).strip()
    if len(raw_norm) - len(vis_norm) > 30:
        result["issues"].append({
            "type": "hidden_text_discrepancy",
            "raw_len": len(raw_norm),
            "visible_len": len(vis_norm),
            "hidden_len": len(raw_norm) - len(vis_norm),
        })

    high = {
        "white_text", "offscreen_text", "invisible_text_mode",
        "suspicious_metadata", "suspicious_pattern", "hidden_text_discrepancy",
    }
    if any(i["type"] in high for i in result["issues"]):
        result["severity"] = "high"
    elif result["issues"]:
        result["severity"] = "low"
    return result


def main():
    ap = argparse.ArgumentParser(
        description="Scan PDF files for hidden text layers and prompt-injection payloads."
    )
    ap.add_argument("paths", nargs="+", help="PDF files or directories")
    ap.add_argument("--json", action="store_true", help="emit JSON")
    args = ap.parse_args()

    files = []
    for p in args.paths:
        pp = Path(p)
        if pp.is_dir():
            files.extend(sorted(pp.glob("*.pdf")))
        elif pp.is_file():
            files.append(pp)
        else:
            print(f"Not found: {p}", file=sys.stderr)

    if not files:
        print("No PDF files to scan.", file=sys.stderr)
        return 1

    results = [scan_pdf(f) for f in files]

    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
        return 0

    for r in results:
        print("=" * 70)
        print(f"File: {r['path']}")
        print(f"Severity: {r['severity']}")
        if not r["issues"]:
            print("  OK - no issues detected")
            continue
        for issue in r["issues"]:
            itype = issue["type"]
            rest = {k: v for k, v in issue.items() if k != "type"}
            print(f"  [{itype}] {json.dumps(rest, ensure_ascii=False)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
