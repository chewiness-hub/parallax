"""Inline web/ sources and the extracted data into one self-contained parallax.html.

The page must render offline: no <script src>, no stylesheet link, no network reference.
"""
import base64
import json
import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def art_style(root: pathlib.Path) -> str:
    """The backdrop image as a CSS custom property. Inlined so the page stays self-contained."""
    art = root / 'assets' / 'backdrop.webp'
    if not art.exists():
        return ':root{--art:none}'
    b64 = base64.b64encode(art.read_bytes()).decode()
    return f":root{{--art:url(data:image/webp;base64,{b64})}}"


def payload(data: dict) -> str:
    """JSON safe to place inside an inline <script>.

    The data is text off the disk — skill descriptions, memory notes, doc snippets, including
    skills written by someone else. A literal ``</script>`` inside any of them would close the
    tag early and turn the rest of the file into markup, so every ``<`` is emitted as the JSON
    escape ``\\u003c``: still valid JSON, and no string in the data can alter the document.
    """
    return json.dumps(data, separators=(',', ':')).replace('<', '\\u003c')


def inline(page: str, css: str, js: str, data: dict, art: str = ':root{--art:none}') -> str:
    """Substitute the placeholders in page.html with real content."""
    return (page
            .replace('<!--{{ART}}-->', art)
            .replace('<!--{{CSS}}-->', css)
            .replace('<!--{{JS}}-->', js)
            .replace('__DATA__', payload(data)))


def build(root: pathlib.Path = ROOT) -> tuple[pathlib.Path, int]:
    """Build parallax.html from web/ + parallax-data.json. Returns (path, byte length)."""
    web = root / 'web'
    data = json.loads((root / 'parallax-data.json').read_text(encoding='utf-8'))
    html = inline(
        (web / 'page.html').read_text(encoding='utf-8'),
        (web / 'style.css').read_text(encoding='utf-8'),
        (web / 'app.js').read_text(encoding='utf-8'),
        data,
        art_style(root),
    )
    out = root / 'parallax.html'
    tmp = out.with_name(f'.{out.name}.{os.getpid()}.tmp')
    tmp.write_text(html, encoding='utf-8')   # never the platform default: Windows is cp1252
    os.replace(tmp, out)      # a concurrent request must never read a half-written page
    return out, len(html.encode())


if __name__ == '__main__':
    path, size = build()
    print(f'{path} {size} bytes')
