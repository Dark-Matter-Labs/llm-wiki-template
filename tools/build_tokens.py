#!/usr/bin/env python3
"""
build_tokens.py — generate docs/assets/xco-tokens.css and design/DESIGN.md from design/xco.tokens.json.

DESIGN.md is the same tokens in Google's DESIGN.md shape (a values block, then plain sections), so any
design agent can build in xCO from one file. Added 7 December 2026 after reading VoltAgent/awesome-design-md.

The JSON is the source of truth. The CSS is derived and must never be hand-edited;
`--check` fails if the committed CSS has drifted from the JSON, so CI catches an
edit to the wrong file.

The register model
------------------
Register and theme are two axes and were being conflated by both predecessors.

  register  AUTHORED     paper | inverse — a section-level rhetorical choice
  theme     ENVIRONMENTAL light | dark   — the reader's preference

`inverse` means maximal contrast against the CURRENT ground, not a fixed dark
colour. So in a light theme it is a dark band in a light document; in a dark theme
it is a light band in a dark one. The rhetorical move survives either way, which is
what "inverse is not a dark-mode proxy" was protecting — while the reader still
gets the theme they asked for.

In CSS that falls out as a swap: the theme decides which value set `:root` carries,
and `[data-register="inverse"]` always carries the other one.

Usage:
  python3 tools/build_tokens.py            # write the CSS
  python3 tools/build_tokens.py --check    # exit 1 if the CSS or DESIGN.md is out of date
"""

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "design", "xco.tokens.json")
OUT = os.path.join(HERE, "..", "docs", "assets", "xco-tokens.css")
DESIGN_MD = os.path.join(HERE, "..", "design", "DESIGN.md")

ALIAS = re.compile(r"^\{([a-zA-Z0-9_.]+)\}$")


def load():
    with open(SRC, encoding="utf-8") as fh:
        return json.load(fh)


def walk(node, path=()):
    """Yield (path, value) for every token, skipping $-metadata."""
    if isinstance(node, dict):
        if "$value" in node:
            yield path, node["$value"]
            return
        for k, v in node.items():
            if k.startswith("$"):
                continue
            yield from walk(v, path + (k,))


def resolve(value, index, seen=()):
    """Follow {dotted.path} aliases to a literal."""
    if isinstance(value, list):
        return ", ".join(f'"{v}"' if " " in v else v for v in value)
    if not isinstance(value, str):
        return str(value)
    m = ALIAS.match(value.strip())
    if not m:
        return value
    target = m.group(1)
    if target in seen:
        raise ValueError(f"circular alias: {' -> '.join(seen)} -> {target}")
    if target not in index:
        raise ValueError(f"alias points at nothing: {{{target}}}")
    return resolve(index[target], index, seen + (target,))


def build_index(doc):
    return {".".join(p): v for p, v in walk(doc)}


def css_name(path):
    """primitive.color.paper.050 -> --paper-050 ; semantic.meaning.risk -> --meaning-risk"""
    parts = list(path)
    if parts[0] in ("primitive", "semantic", "component", "register"):
        parts = parts[1:]
    if parts and parts[0] == "color":
        parts = parts[1:]
    return "--" + "-".join(parts)


def emit_block(doc, index, prefix, skip=()):
    """CSS declarations for every token under `prefix`."""
    lines = []
    for path, raw in walk(doc):
        dotted = ".".join(path)
        if not dotted.startswith(prefix):
            continue
        if any(dotted.startswith(s) for s in skip):
            continue
        rel = path[len(prefix.split(".")):] if prefix else path
        lines.append((css_name(path if not prefix else ("x",) + rel),
                      resolve(raw, index)))
    return lines


def render():
    doc = load()
    index = build_index(doc)
    meta = doc["$extensions"]["org.xco"]

    def decls(prefix, rename=None):
        out = []
        for path, raw in walk(doc):
            dotted = ".".join(path)
            if not dotted.startswith(prefix + "."):
                continue
            tail = path[len(prefix.split(".")):]
            name = "--" + "-".join(t for t in tail if t != "color")
            if rename:
                name = rename(name)
            out.append((name, resolve(raw, index)))
        return out

    # --- the two value sets the theme swaps between -------------------------
    paper = (decls("semantic.surface", lambda n: n.replace("--", "--surface-", 1))
             + decls("semantic.text",   lambda n: n.replace("--", "--text-", 1))
             + decls("semantic.border", lambda n: n.replace("--", "--border-", 1))
             + decls("semantic.meaning", lambda n: n.replace("--", "--meaning-", 1))
             + decls("semantic.tint",    lambda n: n.replace("--", "--tint-", 1))
             # v8.1: the accent is its own token. A palette without it emits nothing here.
             + decls("semantic.accent",  lambda n: n.replace("--", "--accent-", 1)))
    inverse = (decls("register.inverse.surface", lambda n: n.replace("--", "--surface-", 1))
               + decls("register.inverse.text",   lambda n: n.replace("--", "--text-", 1))
               + decls("register.inverse.border", lambda n: n.replace("--", "--border-", 1))
               + decls("register.inverse.meaning", lambda n: n.replace("--", "--meaning-", 1))
               + decls("register.inverse.tint",    lambda n: n.replace("--", "--tint-", 1))
               + decls("register.inverse.accent",  lambda n: n.replace("--", "--accent-", 1)))

    # --- everything that does not change with register or theme -------------
    stable = []
    for prefix, pre in (("primitive.font.family", "--font-"),
                        ("primitive.font.size", "--size-"),
                        ("primitive.font.lineHeight", "--leading-"),
                        ("primitive.font.tracking", "--tracking-"),
                        ("primitive.font.weight", "--weight-"),
                        ("primitive.space", "--space-"),
                        ("primitive.size", "--measure-"),
                        ("primitive.radius", "--radius-"),
                        ("primitive.stroke", "--stroke-"),
                        ("primitive.duration", "--duration-"),
                        ("primitive.easing", "--easing-"),
                        ("primitive.breakpoint", "--bp-")):
        for path, raw in walk(doc):
            if ".".join(path).startswith(prefix + "."):
                stable.append((pre + "-".join(path[len(prefix.split(".")):]),
                               resolve(raw, index)))
    for prefix, pre in (("domain", "--domain-"),
                        # the v8.1 identity scales, static across registers, when present
                        ("primitive.color.field", "--field-"),
                        ("primitive.color.signal", "--signal-"),
                        ("primitive.color.matter", "--matter-"),
                        ("semantic.orientation", "--orient-"),
                        ("semantic.measure", "--measure-"),
                        ("semantic.motion.duration", "--motion-"),
                        ("semantic.motion.easing", "--ease-")):
        for path, raw in walk(doc):
            if ".".join(path).startswith(prefix + "."):
                stable.append((pre + "-".join(path[len(prefix.split(".")):]),
                               resolve(raw, index)))
    # component markers and shapes, as CSS strings
    def kebab(x):
        return re.sub(r"(?<!^)(?=[A-Z])", "-", x).lower()

    comp = []
    for path, raw in walk(doc):
        if ".".join(path).startswith("component."):
            comp.append(("--" + "-".join(kebab(p) for p in path[1:]), f'"{raw}"'))

    def block(pairs, indent="  "):
        return "\n".join(f"{indent}{k}: {v};" for k, v in pairs)

    rm = meta["registerModel"]
    return f"""/* ==========================================================================
   xCO tokens v{meta['version']} — GENERATED from design/xco.tokens.json
   Do not edit this file. Run: python3 tools/build_tokens.py
   --------------------------------------------------------------------------
   {rm['principle']}

     register  {rm['register'][:64]}
     theme     {rm['theme'][:64]}

   {rm['resolution'][:76]}
   {rm['resolution'][76:152]}

   Accessibility is enforced, not described: tools/test_tokens.py fails CI on a
   violation. Known measured limit — {meta['accessibilityContract']['knownLimit'][:60]}
   ========================================================================== */

:root {{
  /* --- stable across register and theme --- */
{block(stable)}

  /* --- component markers and shapes: the second channel --- */
{block(comp)}

  /* --- paper register --- */
{block(paper)}
}}

/* The inverse register: authored, and always the opposite ground to its theme. */
[data-register="inverse"] {{
{block(inverse)}
}}

/* Dark theme swaps which value set is the page and which is the inverse band. */
@media (prefers-color-scheme: dark) {{
  :root:not([data-theme="light"]) {{
{block(inverse, "    ")}
  }}
  :root:not([data-theme="light"]) [data-register="inverse"] {{
{block(paper, "    ")}
  }}
}}

:root[data-theme="dark"] {{
{block(inverse, "    ")}
}}
:root[data-theme="dark"] [data-register="inverse"] {{
{block(paper, "    ")}
}}

/* --------------------------------------------------------------------------
   Compatibility layer.

   Three vocabularies preceded this file and 125 published pages still speak them.
   These aliases are generated, so they cannot drift from the tokens they point at,
   and they are the ONLY place old names survive. New work uses the names above.

   v1  (xco.css / xco-dusk.css)  --shadow --highlight --midtone --midtone-ink
   v2  (this morning's extraction) --paper --ink --rule --serif --s1..--s7
   -------------------------------------------------------------------------- */
:root {{
  /* v1 */
  --shadow: var(--text-primary);
  --highlight: var(--surface-page);
  --midtone: var(--domain-bio-base);
  --midtone-ink: var(--domain-bio-ink);
  --midtone-lift: var(--domain-bio-ink);
  /* v2 */
  --paper: var(--surface-page);
  --paper-deep: var(--surface-quiet);
  --panel: var(--surface-raised);
  --ink: var(--text-primary);
  --ink-soft: var(--text-secondary);
  --ink-faint: var(--text-muted);
  --rule: var(--border-default);
  --serif: var(--font-serif);
  --sans: var(--font-sans);
  --mono: var(--font-mono);
  --measure: var(--measure-prose);
  --content: min(var(--measure-canvas), calc(100vw - 128px));
  --touch: var(--measure-hitTarget);
  --t-fast: var(--motion-interaction);
  --t-mid: var(--motion-stateChange);
  --t-slow: var(--motion-semanticOpen);
  --ease: var(--ease-default);
  --s1: var(--space-100); --s2: var(--space-150); --s3: var(--space-300);
  --s4: var(--space-400); --s5: var(--space-600); --s6: var(--space-1200);
  --s7: var(--space-1600);
  --bio: var(--domain-bio-base); --inst: var(--domain-inst-base);
  --tech: var(--domain-tech-base); --culture: var(--domain-culture-base);
  --bio-ink: var(--domain-bio-ink); --inst-ink: var(--domain-inst-ink);
  --tech-ink: var(--domain-tech-ink); --culture-ink: var(--domain-culture-ink);
  --bio-tint: var(--domain-bio-tint); --inst-tint: var(--domain-inst-tint);
  --tech-tint: var(--domain-tech-tint); --culture-tint: var(--domain-culture-tint);
  --grain: var(--border-default); --grain-blend: multiply; --grain-opacity: .16;
  --elevation: 0 18px 70px rgba(33, 30, 22, .18);
  --label: 210px; --gutter: 42px; --hang: 252px;
  --phi-major: 61.8fr; --phi-minor: 38.2fr;
}}

@media (prefers-reduced-motion: reduce) {{
  :root {{
    --motion-interaction: var(--duration-instant);
    --motion-stateChange: var(--duration-instant);
    --motion-semanticOpen: var(--duration-instant);
    --motion-enunciation: var(--duration-instant);
    --motion-hold: var(--duration-instant);
  }}
}}
"""


# --- DESIGN.md -------------------------------------------------------------------
# Every colour gets one short name, used in the values block and as {colors.name} in the prose,
# so a hex code appears once. Names come from the token path; nothing here invents a value.
COLOR_GROUPS = (
    ("semantic.surface", "surface"), ("semantic.text", "text"), ("semantic.border", "border"),
    ("semantic.accent", "accent"), ("semantic.meaning", "meaning"), ("semantic.tint", "tint"),
    ("semantic.orientation", "orient"), ("domain", "domain"),
)
# The space description says these steps are apparatus, "NOT a second scale", so they stay out.
APPARATUS_SPACE = {"025", "075", "250", "500", "1000", "2400"}


def _desc(doc, path):
    node = doc
    for k in path.split("."):
        node = node.get(k, {}) if isinstance(node, dict) else {}
    return node.get("$description", "") if isinstance(node, dict) else ""


def _under(doc, prefix):
    n = len(prefix.split("."))
    return [(p[n:], v) for p, v in walk(doc) if ".".join(p).startswith(prefix + ".")]


def _colors(doc, index):
    out = []
    for prefix, short in COLOR_GROUPS:
        for tail, raw in _under(doc, prefix):
            if short == "domain" and tail[-1] not in ("base", "ink", "tint"):
                continue
            parts = [short] + [t for t in tail if t != "base"]
            out.append(("-".join(parts), resolve(raw, index),
                        _desc(doc, ".".join((prefix,) + tail))))
    return out


def _yaml_str(v):
    return '"' + str(v).replace('"', "'") + '"'


def render_design_md():
    doc = load()
    index = build_index(doc)
    meta = doc["$extensions"]["org.xco"]
    rm, ac = meta["registerModel"], meta["accessibilityContract"]
    colors = _colors(doc, index)
    ref = {name: f"`{{colors.{name}}}` ({value})" for name, value, _ in colors}

    fm = ["---", "version: alpha", "name: xCO",
          "description: " + _yaml_str("xCO's design tokens: warm paper, blue-black ink, one ember accent, "
                                      "and meaning colours that always travel with a text marker and a shape."),
          "", "colors:"]
    fm += [f"  {n}: {_yaml_str(v)}" for n, v, _ in colors]
    fm += ["", "typography:"]
    for tail, raw in _under(doc, "primitive.font.family"):
        fm += [f"  {tail[0]}:", f"    fontFamily: {_yaml_str(resolve(raw, index))}"]
    fm += ["", "rounded:"]
    fm += [f"  {t[0]}: {resolve(v, index)}" for t, v in _under(doc, "primitive.radius")]
    fm += ["", "spacing:"]
    fm += [f'  "{t[0]}": {resolve(v, index)}' for t, v in _under(doc, "primitive.space")
           if t[0] not in APPARATUS_SPACE]
    fm.append("---")

    def table(head, rows):
        return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
                         + ["| " + " | ".join(r) + " |" for r in rows])

    def colour_rows(short):
        return [(ref[n], d or "—") for n, _, d in colors if n == short or n.startswith(short + "-")]

    def scale(prefix):
        return ", ".join(f"{t[-1]} {resolve(v, index)}" for t, v in _under(doc, prefix))

    second = []
    for tail, raw in _under(doc, "component.meaning"):
        if tail[-1] == "marker":
            shape = index.get(f"component.meaning.{tail[0]}.shape", "—")
            second.append((ref.get(f"meaning-{tail[0]}", tail[0]), f"`{raw}`", shape))
    standing = [(f"`{raw}`", index.get(f"component.epistemicStanding.{t[0]}.lineCue", "—"))
                for t, raw in _under(doc, "component.epistemicStanding") if t[-1] == "marker"]
    domains = [(ref[f"domain-{d}"], f"`{index[f'domain.{d}.marker']}`", index[f"domain.{d}.shape"])
               for d in ("bio", "inst", "tech", "culture") if f"domain.{d}.marker" in index]
    inverse = [(".".join(t), f"`{resolve(v, index)}`", _desc(doc, "register.inverse." + ".".join(t)) or "—")
               for t, v in _under(doc, "register.inverse")]

    dont = [f"- {r}" for r in ac["rules"]] + ["", "From the token descriptions:", ""]
    for path in ("semantic.surface.structural", "semantic.border.default", "semantic.accent.surface",
                 "semantic.orientation", "primitive.space"):
        d = _desc(doc, path)
        if d:
            dont.append(f"- `{path}`: {d}")

    body = f"""
<!-- Generated from design/xco.tokens.json by tools/build_tokens.py. Do not edit; edit the JSON and re-run. -->

# xCO design tokens, for design agents

Version {meta['version']}, {meta['status']}, dated {meta['date']}. Palette: {meta.get('repaintedTo', 'not stated')}

This file holds what the token source states, and nothing more. The xCO visual guide, filed in the xCO team wiki
as "xCO Visual Identity — Dusk Tritone", wins wherever the two differ.

## Overview

{rm['principle']}

- **Register (authored):** {rm['register']}
- **Theme (the reader's):** {rm['theme']}
- **How they meet:** {rm['resolution']}

## Colors

Ground and text:

{table(("Token", "Role"), colour_rows("surface") + colour_rows("text"))}

Borders:

{table(("Token", "Role"), colour_rows("border"))}

The accent. {_desc(doc, "semantic.accent")}

{table(("Token", "Role"), colour_rows("accent"))}

Meaning colours. {_desc(doc, "semantic.meaning")}

{table(("Token", "Role"), colour_rows("meaning") + colour_rows("tint"))}

Orientation. {_desc(doc, "semantic.orientation")}

{table(("Token", "Role"), colour_rows("orient"))}

Domains. {doc['domain'].get('$description', '')}

{table(("Token", "Role"), colour_rows("domain"))}

The inverse register. {doc['register'].get('$description', '')}

{table(("Token", "Value", "Role"), inverse)}

## Meaning needs a second channel

Colour never carries meaning alone. Each meaning ships with its text marker and its shape.

{table(("Colour", "Marker", "Shape"), second)}

How sure a claim is shows in the line style:

{table(("Marker", "Line"), standing)}

Domains:

{table(("Colour", "Marker", "Shape"), domains)}

## Typography

Families, from `primitive.font.family`. {_desc(doc, "primitive.font.family.serif")}

{table(("Family", "Stack"), [(t[0], f"`{resolve(v, index)}`") for t, v in _under(doc, "primitive.font.family")])}

- **Sizes:** {scale("primitive.font.size")}
- **Line heights:** {scale("primitive.font.lineHeight")}
- **Tracking:** {scale("primitive.font.tracking")}
- **Weights:** {scale("primitive.font.weight")}

## Layout

- **Spacing:** {", ".join(f"{t[0]} {resolve(v, index)}" for t, v in _under(doc, "primitive.space") if t[0] not in APPARATUS_SPACE)}. {_desc(doc, "primitive.space")}
- **Measures:** {scale("primitive.size")}
- **Breakpoints:** {scale("primitive.breakpoint")}

## Shapes

- **Corners:** {scale("primitive.radius")}
- **Strokes:** {scale("primitive.stroke")}

## Motion

- **Durations:** {scale("primitive.duration")}
- **Easing:** {"; ".join(f"{t[-1]} `{resolve(v, index)}`" for t, v in _under(doc, "primitive.easing"))}
- **Reduced motion:** the generated CSS sets every motion duration to `instant` when the reader asks for less motion.

## Do's and Don'ts

Enforced by `{ac['enforcement'].split(' ')[0]}`:

{chr(10).join(dont)}

## Known Gaps

- {ac['knownLimit']}
- The tokens hold no logo, imagery, illustration, component looks or voice. Read the xCO visual guide for those.
- The font stacks use system fonts by rule: no webfonts. Read the guide for the licensed faces it names.
"""
    return "\n".join(fm) + "\n" + body


def main(argv=None):
    ap = argparse.ArgumentParser(description="Generate the token CSS from the JSON source.")
    ap.add_argument("--check", action="store_true",
                    help="exit 1 if the committed CSS differs from the JSON")
    args = ap.parse_args(argv)

    try:
        css = render()
        md = render_design_md()
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    existing = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else None
    existing_md = open(DESIGN_MD, encoding="utf-8").read() if os.path.exists(DESIGN_MD) else None
    if args.check:
        if existing_md != md:
            print("error: design/DESIGN.md is out of date with design/xco.tokens.json.\n"
                  "       It is generated. Run: python3 tools/build_tokens.py", file=sys.stderr)
            return 1
        if existing == css:
            print("  tokens CSS and DESIGN.md are in sync with the JSON source.")
            return 0
        print("error: docs/assets/xco-tokens.css is out of date with design/xco.tokens.json.\n"
              "       The CSS is generated. Edit the JSON, then run:\n"
              "         python3 tools/build_tokens.py", file=sys.stderr)
        return 1

    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(css)
    with open(DESIGN_MD, "w", encoding="utf-8") as fh:
        fh.write(md)
    n = css.count("--")
    print(f"  wrote {os.path.relpath(OUT)} — {n} declarations from {os.path.relpath(SRC)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
