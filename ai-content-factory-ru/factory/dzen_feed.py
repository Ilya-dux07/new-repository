"""Build public static Dzen RSS and article pages; Dzen import stays gated."""
from datetime import datetime, timezone
from html import escape
from pathlib import Path
import json
import os
import re
import xml.etree.ElementTree as ET

import cairosvg

from .visuals import render_cover

ROOT = Path(__file__).resolve().parents[1]
PACKS = ROOT / "docs" / "editorial-packs"
REPO_ROOT = ROOT.parent
OUTPUT = REPO_ROOT / "docs" / "dzen"
BASE_URL = os.environ.get("DZEN_PUBLIC_BASE_URL", "https://ilya-dux07.github.io/new-repository/dzen").rstrip("/")
CHANNEL_TITLE = "ТЕХНОБЫТ — цифровой быт без переплат"
CHANNEL_DESCRIPTION = "Практические инструкции о смартфонах, Android и цифровой безопасности."


def section(markdown, heading):
    lines = markdown.splitlines()
    start = next((i for i, line in enumerate(lines)
                  if line.startswith("#") and heading.lower() in line.lower()), None)
    if start is None:
        return ""
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("#")), len(lines))
    return "\n".join(lines[start + 1:end]).strip()


def markdown_to_html(source):
    blocks = []
    for raw in re.split(r"\n\s*\n", source.strip()):
        value = raw.strip()
        if not value:
            continue
        if value.startswith("#"):
            level = min(len(value) - len(value.lstrip("#")), 6)
            blocks.append(f"<h{level}>{escape(value[level:].strip())}</h{level}>")
        elif re.match(r"^[-*]\s+", value):
            items = re.findall(r"^[-*]\s+(.+)$", value, re.MULTILINE)
            blocks.append("<ul>" + "".join(f"<li>{escape(x)}</li>" for x in items) + "</ul>")
        elif re.match(r"^\d+[.)]\s+", value):
            items = re.findall(r"^\d+[.)]\s+(.+)$", value, re.MULTILINE)
            blocks.append("<ol>" + "".join(f"<li>{escape(x)}</li>" for x in items) + "</ol>")
        else:
            clean = re.sub(r"\*\*(.+?)\*\*", r"\1", value)
            blocks.append(f"<p>{escape(clean).replace(chr(10), '<br>')}</p>")
    return "\n".join(blocks)


def approved_packs():
    eligible = []
    for path in sorted(PACKS.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        content = path.read_text(encoding="utf-8")
        status_line = next((x for x in content.splitlines() if x.startswith("- Статус:")), "")
        final_line = next((x for x in content.splitlines() if x.startswith("**Финальный статус:**")), "")
        status_parts = status_line.split(chr(96))
        final_parts = final_line.split(chr(96))
        status = status_parts[1].strip().lower() if len(status_parts) > 2 else ""
        final_status = final_parts[1].strip().lower() if len(final_parts) > 2 else ""
        checklist = re.findall(r"^\s*-\s*\[([ xX])\]", content, re.MULTILINE)
        if status != "approved" or final_status != "approved":
            continue
        if not checklist or any(mark.lower() != "x" for mark in checklist):
            continue
        title = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
        article = section(content, "Статья")
        if title and article:
            eligible.append({"id": path.stem, "title": title.group(1).strip(),
                             "article_html": markdown_to_html(article)})
    return eligible


def build(output_dir=OUTPUT, articles=None):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    articles = approved_packs() if articles is None else articles
    now = datetime.now(timezone.utc)
    channel = ET.Element("channel")
    for tag, value in [("title", CHANNEL_TITLE), ("link", BASE_URL),
                       ("description", CHANNEL_DESCRIPTION), ("language", "ru"),
                       ("lastBuildDate", now.strftime("%a, %d %b %Y %H:%M:%S GMT"))]:
        ET.SubElement(channel, tag).text = value
    cards = []
    for article in articles:
        article_id = re.sub(r"[^a-zA-Z0-9_-]", "", str(article["id"]))[:80]
        if not article_id:
            raise ValueError("Unsafe or empty editorial article id")
        cover_dir = output_dir / "assets"
        cover_dir.mkdir(parents=True, exist_ok=True)
        cover_path = cover_dir / f"{article_id}.png"
        svg = render_cover(article["title"], "Практические инструкции без мифов", "A")
        cairosvg.svg2png(bytestring=svg.encode("utf-8"), write_to=str(cover_path))
        cover_url = f"{BASE_URL}/assets/{article_id}.png"
        article_url = f"{BASE_URL}/{article_id}/"

        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = article["title"]
        ET.SubElement(item, "link").text = article_url
        ET.SubElement(item, "guid", {"isPermaLink": "false"}).text = article_id
        ET.SubElement(item, "description").text = article["article_html"]
        ET.SubElement(item, "enclosure", {
            "url": cover_url, "length": str(cover_path.stat().st_size), "type": "image/png"
        })

        folder = output_dir / article_id
        folder.mkdir(parents=True, exist_ok=True)
        page = (
            "<!doctype html><html lang='ru'><head><meta charset='utf-8'>"
            f"<title>{escape(article['title'])}</title></head><body><main>"
            f"<h1>{escape(article['title'])}</h1>"
            f"<img src='{escape(cover_url)}' alt='{escape(article['title'])}' "
            "width='1200' height='675'>"
            f"{article['article_html']}</main></body></html>"
        )
        (folder / "index.html").write_text(page, encoding="utf-8")
        cards.append(f'<li><a href="{escape(article_id)}/">{escape(article["title"])}</a></li>')

    rss = ET.Element("rss", {"version": "2.0"})
    rss.append(channel)
    ET.ElementTree(rss).write(output_dir / "rss.xml", encoding="utf-8", xml_declaration=True)
    index = (
        "<!doctype html><html lang='ru'><meta charset='utf-8'><title>ТЕХНОБЫТ</title>"
        "<body><h1>ТЕХНОБЫТ</h1>"
        "<p>Предпросмотр сборки; импорт в Дзен выключен до подтверждения совместимости источника.</p>"
        f"<p>Одобренных статей: {len(articles)}</p><ul>{''.join(cards)}</ul>"
        "<a href='rss.xml'>RSS</a></body></html>"
    )
    (output_dir / "index.html").write_text(index, encoding="utf-8")
    manifest = {
        "approved_article_count": len(articles),
        "public_deploy_enabled": True,
        "dzen_import_enabled": False,
        "base_url_configured": BASE_URL.startswith("https://") and "example.invalid" not in BASE_URL,
        "covers_generated": len(articles),
        "generated_at": now.isoformat(),
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Dzen RSS bundle: {len(articles)} approved articles; feed URL: {BASE_URL}/rss.xml; import remains disabled.")
    return manifest


if __name__ == "__main__":
    build()
