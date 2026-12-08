#!/usr/bin/env python3
"""
paper-triage — scan a folder of academic PDFs, build a CSV index,
detect duplicates by SHA-256, and summarise duplicates / missing files.

Pure Python 3 standard library only. No dependencies.

Usage:
    python paper_triage.py /path/to/papers
    python paper_triage.py /path/to/papers -o index.csv --summary summary.txt -r
    python paper_triage.py /path/to/papers --manifest expected.txt
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import re
import sys
import zlib
from pathlib import Path


# ---------------------------------------------------------------------------
# Core helpers
# ---------------------------------------------------------------------------

def sha256_of_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Return the SHA-256 hex digest of a file, read in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def human_size(num_bytes: int) -> str:
    """Format a byte count as a short human-readable string."""
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return f"{size:.1f} GB"  # pragma: no cover


def _decompressed_streams(data: bytes) -> bytes:
    """Best-effort: decompress FlateDecode streams and return their bytes.

    Many PDFs compress page-tree objects, so the plain bytes may not contain
    a readable ``/Type /Page`` marker. This tries every stream in the file.
    """
    out = []
    for match in re.finditer(rb"stream\r?\n", data):
        start = match.end()
        end = data.find(b"endstream", start)
        if end == -1:
            continue
        raw = data[start:end].strip(b"\r\n")
        try:
            out.append(zlib.decompress(raw))
        except zlib.error:
            continue
    return b"\n".join(out)


def count_pdf_pages(path: Path) -> int | None:
    """Estimate the page count of a PDF without any third-party library.

    Strategy (first hit wins):
    1. Count ``/Type /Page`` objects (excluding ``/Pages``) in the raw and
       decompressed content.
    2. Fall back to the largest ``/Count N`` in a ``/Type /Pages`` object.
    Returns None when the count cannot be determined.
    """
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if not data.startswith(b"%PDF"):
        return None

    haystack = data + b"\n" + _decompressed_streams(data)

    # 1) Direct page objects: "/Type /Page" not followed by "s".
    pages = len(re.findall(rb"/Type\s*/Page(?![s\w])", haystack))
    if pages:
        return pages

    # 2) Page-tree root count.
    counts = [int(n) for n in re.findall(rb"/Type\s*/Pages\b[^>]*?/Count\s+(\d+)", haystack, re.S)]
    if counts:
        return max(counts)

    return None


def scan_folder(folder: Path, recursive: bool = False) -> list[dict]:
    """Scan *folder* for PDFs and return one metadata dict per file."""
    pattern = "**/*.pdf" if recursive else "*.pdf"
    records = []
    for pdf in sorted(folder.glob(pattern)):
        if not pdf.is_file():
            continue
        try:
            size = pdf.stat().st_size
            digest = sha256_of_file(pdf)
            pages = count_pdf_pages(pdf)
            error = ""
        except OSError as exc:  # unreadable file: keep a record, flag it
            size, digest, pages, error = 0, "", None, str(exc)
        records.append(
            {
                "filename": pdf.name,
                "relative_path": str(pdf.relative_to(folder)),
                "size_bytes": size,
                "size_human": human_size(size),
                "pages": pages if pages is not None else "",
                "sha256": digest,
                "is_duplicate": "",  # filled in by mark_duplicates()
                "error": error,
            }
        )
    return records


def find_duplicates(records: list[dict]) -> dict[str, list[dict]]:
    """Group records by SHA-256; return only groups with 2+ files."""
    by_hash: dict[str, list[dict]] = {}
    for rec in records:
        if rec["sha256"]:
            by_hash.setdefault(rec["sha256"], []).append(rec)
    return {h: group for h, group in by_hash.items() if len(group) > 1}


def mark_duplicates(records: list[dict], duplicates: dict[str, list[dict]]) -> None:
    dup_hashes = set(duplicates)
    for rec in records:
        rec["is_duplicate"] = "yes" if rec["sha256"] in dup_hashes else "no"


def load_manifest(manifest: Path) -> list[str]:
    """Read an expected-files list: one filename per line, '#' = comment."""
    names = []
    for line in manifest.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            names.append(line)
    return names


def find_missing(records: list[dict], expected: list[str]) -> list[str]:
    present = {rec["filename"] for rec in records}
    return [name for name in expected if name not in present]


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

CSV_FIELDS = [
    "filename", "relative_path", "size_bytes", "size_human",
    "pages", "sha256", "is_duplicate", "error",
]


def write_csv(records: list[dict], out_path: Path) -> None:
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(records)


def write_summary(
    records: list[dict],
    duplicates: dict[str, list[dict]],
    missing: list[str],
    folder: Path,
    out_path: Path,
) -> None:
    total_size = sum(int(rec["size_bytes"]) for rec in records)
    unreadable = [rec for rec in records if rec["error"] or rec["pages"] == ""]
    lines = [
        "paper-triage summary",
        "=" * 40,
        f"Folder scanned : {folder}",
        f"PDF files found: {len(records)}",
        f"Total size     : {human_size(total_size)} ({total_size} bytes)",
        f"Duplicate sets : {len(duplicates)}",
        f"Missing files  : {len(missing)}",
        "",
        "Duplicates (same SHA-256):",
    ]
    if duplicates:
        for digest, group in sorted(duplicates.items()):
            lines.append(f"  [{digest[:12]}...] {len(group)} copies:")
            lines += [f"    - {rec['relative_path']}" for rec in group]
    else:
        lines.append("  (none)")

    lines += ["", "Missing files (listed in manifest, not found):"]
    lines += [f"  - {name}" for name in missing] or ["  (none)"]

    lines += ["", "Files with unknown page count or read errors:"]
    if unreadable:
        lines += [f"  - {rec['relative_path']}" for rec in unreadable]
    else:
        lines.append("  (none)")

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="paper-triage",
        description="Index a folder of academic PDFs, detect duplicates "
                    "by SHA-256, and report duplicates / missing files.",
    )
    parser.add_argument("folder", type=Path, help="Folder containing PDFs")
    parser.add_argument("-o", "--output", type=Path, default=Path("paper_index.csv"),
                        help="CSV index to write (default: paper_index.csv)")
    parser.add_argument("--summary", type=Path, default=Path("paper_summary.txt"),
                        help="Text summary to write (default: paper_summary.txt)")
    parser.add_argument("-r", "--recursive", action="store_true",
                        help="Scan sub-folders recursively")
    parser.add_argument("--manifest", type=Path, default=None,
                        help="Text file with one expected filename per line; "
                             "files not found are reported as missing")
    args = parser.parse_args(argv)

    if not args.folder.is_dir():
        print(f"error: not a folder: {args.folder}", file=sys.stderr)
        return 2

    records = scan_folder(args.folder, recursive=args.recursive)
    duplicates = find_duplicates(records)
    mark_duplicates(records, duplicates)
    missing = find_missing(records, load_manifest(args.manifest)) if args.manifest else []

    write_csv(records, args.output)
    write_summary(records, duplicates, missing, args.folder, args.summary)

    print(f"Scanned {len(records)} PDF(s) in {args.folder}")
    print(f"Duplicate sets: {len(duplicates)} | Missing: {len(missing)}")
    print(f"CSV index : {args.output}")
    print(f"Summary   : {args.summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
