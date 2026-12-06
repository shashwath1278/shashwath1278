"""Shared SVG building blocks for SHASH-OS (stdlib only).

Every line of text is drawn on a fixed character grid (CW x LH). textLength forces each
line to exactly len(line) * CW pixels, so ASCII art and columns stay aligned no matter
which monospace font the viewer's browser ends up using.
"""
import html

FONT = ("'JetBrains Mono','Cascadia Mono','SF Mono',SFMono-Regular,Menlo,Consolas,"
        "'DejaVu Sans Mono','Liberation Mono',monospace")
CW = 8.4   # character advance in px
LH = 24    # line height in px (roomy, so screens don't feel cluttered)

THEMES = {
    # GitHub dark mode -> green phosphor monitor with a black bezel
    "dark": {
        "fg": "#3dff7a", "dim": "#1d9446", "hi": "#c9ffda", "acc": "#8dffb4",
        "scr0": "#05190b", "scr1": "#000803",
        "bez0": "#2f2f2f", "bez1": "#101010", "rim": "#050505", "bezhl": "#4c4c4c",
        "label": "#7a7a7a", "led": "#3dff7a", "bar": "#161616", "bartext": "#8a8a8a",
    },
    # GitHub light mode -> amber phosphor monitor with a beige 90s bezel
    "light": {
        "fg": "#ffb000", "dim": "#a86d00", "hi": "#ffe6ad", "acc": "#ffcd57",
        "scr0": "#170d00", "scr1": "#070300",
        "bez0": "#ece5d2", "bez1": "#c6bda5", "rim": "#3a3429", "bezhl": "#fcf9f0",
        "label": "#8b8272", "led": "#ff9d00", "bar": "#d9d0b8", "bartext": "#5d5546",
    },
}


def esc(s):
    return html.escape(s, quote=False)


class Doc:
    """Collects <defs> and body parts, and hands out unique ids."""

    def __init__(self):
        self.defs = []
        self.body = []
        self._n = 0

    def uid(self, prefix="i"):
        self._n += 1
        return f"{prefix}{self._n}"


def line(x, y, segs):
    """One line of text on the grid. segs = [(text, css_class), ...]."""
    full = "".join(t for t, _ in segs).rstrip()
    if not full.strip():
        return ""
    n = len(full)
    parts, used = [], 0
    for t, cls in segs:
        if used >= n:
            break
        t = t[: n - used]
        used += len(t)
        if t:
            parts.append(f'<tspan class="{cls}">{esc(t)}</tspan>')
    return (f'<text x="{x:.1f}" y="{y:.1f}" textLength="{n * CW:.1f}" lengthAdjust="spacing" '
            f'xml:space="preserve">{"".join(parts)}</text>')


def at(t, inner):
    """Hidden until time t (seconds), then stays visible."""
    if not inner:
        return ""
    return f'<g opacity="0"><set attributeName="opacity" to="1" begin="{t:.2f}s" fill="freeze"/>{inner}</g>'


def between(t0, t1, inner):
    """Visible only between t0 and t1."""
    return (f'<g opacity="0"><set attributeName="opacity" to="1" begin="{t0:.2f}s" fill="freeze"/>'
            f'<set attributeName="opacity" to="0" begin="{t1:.2f}s" fill="freeze"/>{inner}</g>')


def until(t, inner):
    """Visible from the start, wiped (like a screen clear) at time t."""
    return f'<g>{inner}<set attributeName="visibility" to="hidden" begin="{t:.2f}s" fill="freeze"/></g>'


def typed(doc, x, y, segs, t0, cps=16.0):
    """Types the line out character by character starting at t0. Returns (svg, t_end)."""
    n = len("".join(t for t, _ in segs).rstrip())
    if n == 0:
        return "", t0
    cid = doc.uid("ty")
    dur = max(n / cps, 0.12)
    vals = ";".join(f"{(i * CW + (3 if i == n else 0)):.1f}" for i in range(n + 1))
    keys = ";".join(f"{i / n:.4f}" for i in range(n + 1))
    doc.defs.append(
        f'<clipPath id="{cid}"><rect x="{x - 1:.1f}" y="{y - 16:.1f}" height="{LH + 4}" width="0">'
        f'<animate attributeName="width" values="{vals}" keyTimes="{keys}" calcMode="discrete" '
        f'begin="{t0:.2f}s" dur="{dur:.2f}s" fill="freeze"/></rect></clipPath>')
    return f'<g clip-path="url(#{cid})">{line(x, y, segs)}</g>', t0 + dur


def cursor(x, y):
    return f'<rect class="cur fgfill" x="{x:.1f}" y="{y - 14:.1f}" width="{CW:.1f}" height="17"/>'


def style(th):
    return f"""<style>
text{{font-family:{FONT};font-size:14px;}}
.fg{{fill:{th['fg']}}}.dim{{fill:{th['dim']}}}.hi{{fill:{th['hi']}}}.acc{{fill:{th['acc']};font-weight:700}}
.fgfill{{fill:{th['fg']}}}.accfill{{fill:{th['acc']}}}.dimfill{{fill:{th['dim']}}}
.cur{{animation:blink 1.06s steps(1,end) infinite}}
@keyframes blink{{50%{{opacity:0}}}}
.flk{{animation:flk 5s infinite}}
@keyframes flk{{0%,46%,54%,100%{{opacity:1}}50%{{opacity:.93}}}}
@media (prefers-reduced-motion:reduce){{.cur,.flk{{animation:none}}}}
</style>"""


def crt_defs(th, sx, sy, sw, sh, rx):
    """Glow, scanlines, vignette and the screen clip used by both images."""
    return f"""
<filter id="glow" x="-5%" y="-5%" width="110%" height="110%">
  <feGaussianBlur stdDeviation="1.25" result="b"/>
  <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
</filter>
<filter id="ledglow" x="-200%" y="-200%" width="500%" height="500%"><feGaussianBlur stdDeviation="2.5"/></filter>
<pattern id="scan" width="4" height="3" patternUnits="userSpaceOnUse"><rect width="4" height="1.2" fill="#000" opacity=".33"/></pattern>
<radialGradient id="scr" cx="50%" cy="45%" r="75%"><stop offset="0" stop-color="{th['scr0']}"/><stop offset="1" stop-color="{th['scr1']}"/></radialGradient>
<radialGradient id="vig" cx="50%" cy="50%" r="72%"><stop offset=".62" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".6"/></radialGradient>
<linearGradient id="glass" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".07"/><stop offset=".35" stop-color="#fff" stop-opacity="0"/></linearGradient>
<linearGradient id="roll" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{th['fg']}" stop-opacity="0"/><stop offset=".5" stop-color="{th['fg']}" stop-opacity=".05"/><stop offset="1" stop-color="{th['fg']}" stop-opacity="0"/></linearGradient>
<clipPath id="screen"><rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" rx="{rx}"/></clipPath>"""


def crt_overlay(sx, sy, sw, sh, rx):
    """Scanlines, rolling refresh bar, vignette and glass reflection on top of the text."""
    return f"""
<g clip-path="url(#screen)" pointer-events="none">
  <rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" fill="url(#scan)"/>
  <rect x="{sx}" y="{sy - 90}" width="{sw}" height="90" fill="url(#roll)">
    <animate attributeName="y" from="{sy - 90}" to="{sy + sh}" dur="7s" repeatCount="indefinite"/>
  </rect>
  <rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" fill="url(#vig)"/>
  <rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" rx="{rx}" fill="url(#glass)"/>
</g>"""


def wrap_svg(w, h, title, defs, body, th):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'role="img" aria-label="{esc(title)}">\n<title>{esc(title)}</title>\n{style(th)}\n'
            f'<defs>{defs}</defs>\n{body}\n</svg>\n')
