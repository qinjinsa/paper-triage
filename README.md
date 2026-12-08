# paper-triage

A tiny, dependency-free Python CLI that triages a folder of academic PDFs:
it builds a CSV index (filename, page count, file size, SHA-256), detects
duplicate files by hash, and writes a plain-text summary of duplicates and
missing files.

Built for researchers who download literature in bulk — e.g. a 100-paper
reading package from CNKI / Web of Science — and need to answer three
questions fast: *What do I have? What do I have twice? What is still missing?*

## Features

- **Zero dependencies** — pure Python 3 standard library (3.9+).
- **CSV index** — one row per PDF: filename, relative path, size (bytes and
  human-readable), page count, SHA-256, duplicate flag.
- **Duplicate detection** — exact, content-based (SHA-256), so renamed
  copies of the same paper are still caught.
- **Missing-file check** — pass a manifest of expected filenames and get a
  list of what has not been downloaded yet.
- **No-library page counting** — page counts are estimated by parsing the
  PDF structure directly, including FlateDecode-compressed object streams.
  Files whose page count cannot be determined are flagged in the summary
  instead of crashing the run.

## Install

No installation needed. Clone and run:

```bash
git clone https://github.com/<your-name>/paper-triage.git
cd paper-triage
python paper_triage.py --help
```

## Usage

```bash
# Basic scan of one folder
python paper_triage.py ~/papers

# Recursive scan, custom output paths
python paper_triage.py ~/papers -r -o index.csv --summary summary.txt

# Check against a list of expected papers (one filename per line)
python paper_triage.py ~/papers --manifest expected.txt
```

## Example output

`paper_index.csv`:

```csv
filename,relative_path,size_bytes,size_human,pages,sha256,is_duplicate,error
paper-a.pdf,paper-a.pdf,18342,17.9 KB,1,a1b2c3...,no,
paper-b.pdf,paper-b.pdf,18342,17.9 KB,1,a1b2c3...,yes,
```

`paper_summary.txt`:

```
paper-triage summary
========================================
Folder scanned : /home/user/papers
PDF files found: 12
Total size     : 48.2 MB (50541313 bytes)
Duplicate sets : 1
Missing files  : 2

Duplicates (same SHA-256):
  [a1b2c3d4e5f6...] 2 copies:
    - paper-b.pdf
    - paper-b-copy.pdf
...
```

## Tests

```bash
python -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).

---

## 中文简介

`paper-triage` 是一个零依赖的 Python 小工具，专门处理成批下载的学术
PDF（比如一次攒下的上百篇文献包）。它会扫描指定文件夹，生成一份 CSV
索引（文件名、页数、大小、SHA-256），按哈希找出重复文件，并输出一份
文本小结：哪些文件重复了、对照清单还有哪些没下到。

```bash
python paper_triage.py ~/论文文件夹 -r --manifest 应下清单.txt
```

无需安装任何第三方库，Python 3.9+ 即可运行。
