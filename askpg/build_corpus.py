"""Turn the PostgreSQL 16 HTML manual into data/corpus.jsonl.

One line per chunk. A chunk never crosses a section boundary, so every chunk
knows exactly which section of the manual it came from. The test questions
point at sections, not chunks: you can change the chunk size and keep the test.

    python -m askpg.build_corpus path/to/postgresql/html
"""
import json
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup

SECTION_CLASSES = {"chapter", "sect1", "sect2", "sect3",
                   "refentry", "refsect1", "refsect2", "refsect3"}
CHAPTERS = [*range(5, 16), *range(19, 33)]      # SQL language and administration
MAX_CHARS = 1500


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def blocks(node):
    """Yield the text blocks of a section, without its nested sections."""
    for child in node.find_all(True, recursive=False):
        classes = set(child.get("class", []))
        if classes & SECTION_CLASSES or classes & {"toc", "titlepage", "navheader", "navfooter"}:
            continue
        if child.name == "pre":
            yield child.get_text().strip()
        elif child.name == "table":
            yield clean(child.get_text(" "))
        elif child.name in {"p", "li", "dt"}:
            yield clean(child.get_text())
        else:
            yield from blocks(child)


def sections(soup):
    """Yield (anchor, title, blocks). A documented setting is its own section."""
    for node in soup.find_all("div", class_=list(SECTION_CLASSES)):
        settings = [dt for dt in node.find_all("dt", id=True)
                    if dt.find_parent("div", class_=list(SECTION_CLASSES)) is node]
        for dt in settings:
            body = dt.find_next_sibling("dd")
            dt.extract()
            if body:
                body.extract()
                yield dt["id"], clean(dt.get_text()).rstrip("# "), list(blocks(body))
        title = node.find(["h1", "h2", "h3", "h4"])
        anchor = node.get("id") or (node.find("a", id=True) or {}).get("id", "")
        if title:
            yield anchor, clean(title.get_text()).rstrip("# "), list(blocks(node))


def pack(parts, limit=MAX_CHARS):
    """Glue whole blocks together until the limit. Split only oversized blocks."""
    current = ""
    for part in parts:
        for piece in [part[i:i + limit] for i in range(0, len(part), limit)]:
            if current and len(current) + len(piece) > limit:
                yield current
                current = ""
            current = f"{current}\n{piece}".strip()
    if current:
        yield current


def main(html_dir: str) -> None:
    out = Path("data/corpus.jsonl")
    pages = total = 0
    with out.open("w") as f:
        for path in sorted(Path(html_dir).glob("*.html")):
            soup = BeautifulSoup(path.read_text(), "html.parser")
            up = soup.select_one(".navheader")
            chapter = re.search(r"Chapter\s(\d+)\.", up.get_text(" ") if up else "")
            is_command = path.name.startswith("sql-") and "SQL Commands" in (up.get_text(" ") if up else "")
            if not is_command and not (chapter and int(chapter[1]) in CHAPTERS):
                continue
            pages += 1
            page_title = clean(soup.title.get_text())
            for anchor, title, parts in sections(soup):
                heading = page_title if title == page_title else f"{page_title} > {title}"
                for n, text in enumerate(pack(p for p in parts if p)):
                    total += 1
                    section = f"{path.stem}#{anchor.lower()}"
                    f.write(json.dumps({"id": f"{section}/{n}", "section": section,
                                        "heading": heading, "text": text}, ensure_ascii=False) + "\n")
    print(f"{pages} pages, {total} chunks -> {out}")


if __name__ == "__main__":
    main(sys.argv[1])
