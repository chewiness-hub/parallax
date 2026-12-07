"""Inline web/ sources and the extracted data into one self-contained parallax.html.

The page must render offline: no <script src>, no stylesheet link, no network reference.
"""
import base64
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def art_style(root: pathlib.Path) -> str:
    """The backdrop image as a CSS custom property. Inlined so the page stays self-contained."""
    art = root / 'assets' / 'backdrop.webp'
    if not art.exists():
        return ':root{--art:none}'
    b64 = base64.b64encode(art.read_bytes()).decode()
    return f":root{{--art:url(data:image/webp;base64,{b64})}}"


def inline(page: str, css: str, js: str, data: dict, art: str = ':root{--art:none}') -> str:
    """Substitute the placeholders in page.html with real content."""
    return (page
            .replace('<!--{{ART}}-->', art)
            .replace('<!--{{CSS}}-->', css)
            .replace('<!--{{JS}}-->', js)
            .replace('__DATA__', json.dumps(data, separators=(',', ':'))))


def build(root: pathlib.Path = ROOT) -> tuple[pathlib.Path, int]:
    """Build parallax.html from web/ + parallax-data.json. Returns (path, byte length)."""
    web = root / 'web'
    data = json.loads((root / 'parallax-data.json').read_text())
    html = inline(
        (web / 'page.html').read_text(),
        (web / 'style.css').read_text(),
        (web / 'app.js').read_text(),
        data,
        art_style(root),
    )
    out = root / 'parallax.html'
    out.write_text(html)
    return out, len(html.encode())


if __name__ == '__main__':
    path, size = build()
    print(f'{path} {size} bytes')
