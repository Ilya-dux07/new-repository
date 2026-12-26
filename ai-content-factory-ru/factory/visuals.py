from html import escape
from pathlib import Path
import hashlib
import re

PALETTE = {
    "A": {"accent": "#38D6C0", "soft": "#17324A", "label": "ПРАКТИКА"},
    "B": {"accent": "#F28B73", "soft": "#3B2934", "label": "БЕЗОПАСНОСТЬ"},
    "C": {"accent": "#F7C65C", "soft": "#3A3427", "label": "ВЫБОР ТЕХНИКИ"},
}

def _wrap_title(value: str, width: int = 18, max_lines: int = 2):
    words = str(value).split()
    lines = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) <= width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
        if len(lines) == max_lines:
            break
    if current and len(lines) < max_lines:
        lines.append(current)
    used = " ".join(lines)
    if len(used) < len(" ".join(words)) and lines:
        lines[-1] = lines[-1][:max(0, width - 1)].rstrip() + "…"
    return lines or ["ПОНЯТНО О ТЕХНИКЕ"]

def render_cover(title: str, subtitle: str = "", cluster_id: str = "A") -> str:
    theme = PALETTE.get(cluster_id, PALETTE["A"])
    lines = _wrap_title(title.upper())
    title_svg = "".join(
        f'<text x="88" y="{300 + i * 82}" fill="#FFFFFF" font-family="Arial,sans-serif" font-size="66" font-weight="800">{escape(line)}</text>'
        for i, line in enumerate(lines)
    )
    sub = escape(str(subtitle)[:72])
    label = theme["label"]
    accent = theme["accent"]
    soft = theme["soft"]
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 675" role="img" aria-labelledby="title desc">
<title id="title">{escape(title)}</title>
<desc id="desc">Original AI Content Factory RU editorial cover.</desc>
<rect width="1200" height="675" fill="#101827"/>
<circle cx="1010" cy="310" r="300" fill="{soft}"/>
<circle cx="1130" cy="80" r="145" fill="#1E4653"/>
<rect x="770" y="135" width="270" height="405" rx="34" fill="#E8F4F5"/>
<rect x="796" y="165" width="218" height="345" rx="20" fill="#20394C"/>
<rect x="826" y="205" width="158" height="16" rx="8" fill="{accent}"/>
<rect x="826" y="250" width="158" height="66" rx="12" fill="#31566A"/>
<circle cx="860" cy="283" r="17" fill="{accent}"/>
<rect x="890" y="272" width="76" height="10" rx="5" fill="#E8F4F5"/>
<rect x="890" y="292" width="54" height="7" rx="3" fill="#A8C0C9"/>
<rect x="826" y="335" width="158" height="66" rx="12" fill="#31566A"/>
<circle cx="860" cy="368" r="17" fill="#F7C65C"/>
<rect x="890" y="357" width="76" height="10" rx="5" fill="#E8F4F5"/>
<rect x="890" y="377" width="54" height="7" rx="3" fill="#A8C0C9"/>
<rect x="826" y="420" width="158" height="52" rx="12" fill="{accent}"/>
<text x="905" y="453" fill="#101827" text-anchor="middle" font-family="Arial,sans-serif" font-size="18" font-weight="700">ПРОВЕРЬ</text>
<text x="88" y="180" fill="{accent}" font-family="Arial,sans-serif" font-size="23" font-weight="700" letter-spacing="4">ЦИФРОВОЙ БЫТ · {label}</text>
{title_svg}
<text x="88" y="492" fill="#C6D5DF" font-family="Arial,sans-serif" font-size="27">{sub}</text>
<rect x="88" y="545" width="240" height="8" rx="4" fill="{accent}"/>
</svg>'''

def generate_covers(drafts, output_dir: Path):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    assets = {}
    for draft in drafts:
        item_id = str(draft.get("id") or hashlib.sha256(str(draft.get("title", "")).encode()).hexdigest()[:12])
        filename = re.sub(r"[^a-zA-Z0-9_-]", "", item_id)[:40] or hashlib.sha256(item_id.encode()).hexdigest()[:12]
        path = output_dir / f"{filename}.svg"
        path.write_text(
            render_cover(
                draft.get("title", "Понятно о технике"),
                draft.get("subtitle", "Практические инструкции без мифов"),
                str(draft.get("cluster_id") or "A"),
            ),
            encoding="utf-8",
        )
        assets[item_id] = f"assets/generated-covers/{filename}.svg"
    return assets
