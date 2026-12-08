"""Apply Sage-code corrections to a run's extract files, before anything is built from them.

8 Dec: add_open_accounts_to_xref.sql (7 Dec) gave 11 new suppliers 1xx codes; suppliers are 5xx (customers 1xx, one
code list in X3). sql/fix_new_supplier_codes_2026-12-07.sql corrects migration.XREF_SAGE_BPS; this applies the same
correction to the extract taken before it, so no re-extract is needed and the files agree with the cross-reference.

    python apply_code_corrections.py <run folder>          (reads <run>/ref/supplier_code_corrections.csv)

A field is changed only when it IS one of the old codes, exactly; the originals are kept in
<run>/extract/before_code_corrections/ and every change is counted in <run>/ref/code_corrections_applied.txt.
Re-runnable: it always starts again from the kept originals. rebuild/run.py calls it when the CSV is there.
"""
import csv
import shutil
import sys
from collections import Counter
from pathlib import Path


def decode(raw):
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16"), "utf-16"
    return raw.decode("utf-8-sig"), "utf-8"


def apply(run):
    run = Path(run)
    corr = run / "ref" / "supplier_code_corrections.csv"
    if not corr.exists():
        return 0
    fix = {r["old_sage_code"].strip(): r["new_sage_code"].strip() for r in csv.DictReader(open(corr, encoding="utf-8"))}
    keep = run / "extract" / "before_code_corrections"
    keep.mkdir(exist_ok=True)
    log, total = [], 0
    for f in sorted((run / "extract").glob("*.txt")):
        orig = keep / f.name
        if not orig.exists():
            shutil.copy2(f, orig)
        text, enc = decode(orig.read_bytes())
        hits = Counter()
        lines = []
        for ln in text.split("\n"):
            end = "\r" if ln.endswith("\r") else ""
            parts = (ln[:-1] if end else ln).split("\t")
            for i, v in enumerate(parts):
                if v.strip() in fix:
                    label = parts[0] if parts[0].isupper() else "(unlabelled)"
                    hits[(label, i, v.strip())] += 1
                    parts[i] = v.replace(v.strip(), fix[v.strip()])
            lines.append("\t".join(parts) + end)
        out = "\n".join(lines)
        f.write_bytes(out.encode("utf-16") if enc == "utf-16" else out.encode("utf-8"))
        n = sum(hits.values())
        total += n
        log.append(f"{f.name}: {n} field(s)" + "".join(f"\n    {lab} col {i}: {old} -> {fix[old]} x{c}"
                                                     for (lab, i, old), c in sorted(hits.items())))
    (run / "ref" / "code_corrections_applied.txt").write_text(
        f"{len(fix)} supplier code corrections ({corr.name}), {total} fields changed\n" + "\n".join(log) + "\n",
        encoding="utf-8")
    return total


if __name__ == "__main__":
    print(apply(sys.argv[1]), "fields corrected")
