"""Unit tests for paper_triage. Run: python -m unittest discover -s tests -v"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from paper_triage import count_pdf_pages, find_duplicates, human_size, sha256_of_file  # noqa: E402


def minimal_pdf(pages: int) -> bytes:
    """Build a tiny but structurally valid uncompressed PDF with N pages."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>"]
    kids = " ".join(f"{3 + i} 0 R" for i in range(pages))
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {pages} >>".encode())
    for _ in range(pages):
        objects.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >>")
    out = [b"%PDF-1.4\n"]
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(sum(len(p) for p in out))
        out.append(f"{i} 0 obj\n".encode() + body + b"\nendobj\n")
    xref_pos = sum(len(p) for p in out)
    xref = [f"xref\n0 {len(objects) + 1}\n".encode(), b"0000000000 65535 f \n"]
    xref += [f"{off:010d} 00000 n \n".encode() for off in offsets]
    out += xref
    out.append(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode())
    return b"".join(out)


class TestPaperTriage(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp())

    def test_page_count_one_and_two(self):
        one = self.tmp / "one.pdf"
        one.write_bytes(minimal_pdf(1))
        two = self.tmp / "two.pdf"
        two.write_bytes(minimal_pdf(2))
        self.assertEqual(count_pdf_pages(one), 1)
        self.assertEqual(count_pdf_pages(two), 2)

    def test_page_count_non_pdf(self):
        bogus = self.tmp / "bogus.pdf"
        bogus.write_bytes(b"not a pdf at all")
        self.assertIsNone(count_pdf_pages(bogus))

    def test_sha256_and_duplicates(self):
        a = self.tmp / "a.pdf"
        a.write_bytes(minimal_pdf(1))
        b = self.tmp / "b-copy.pdf"
        b.write_bytes(minimal_pdf(1))
        self.assertEqual(sha256_of_file(a), sha256_of_file(b))
        records = [
            {"filename": a.name, "sha256": sha256_of_file(a)},
            {"filename": b.name, "sha256": sha256_of_file(b)},
        ]
        self.assertEqual(len(find_duplicates(records)), 1)

    def test_human_size(self):
        self.assertEqual(human_size(512), "512 B")
        self.assertTrue(human_size(2048).endswith("KB"))


if __name__ == "__main__":
    unittest.main()
