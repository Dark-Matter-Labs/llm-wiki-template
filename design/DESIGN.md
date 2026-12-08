---
version: alpha
name: xCO
description: "xCO's design tokens: warm paper, blue-black ink, one ember accent, and meaning colours that always travel with a text marker and a shape."

colors:
  surface-page: "#f4f1e9"
  surface-raised: "#fffffc"
  surface-quiet: "#e9e5dc"
  surface-structural: "#d7d2c8"
  text-primary: "#20201e"
  text-secondary: "#514f4b"
  text-muted: "#686661"
  text-link: "#50649f"
  text-critical: "#60221e"
  border-subtle: "#d7d2c8"
  border-default: "#aaa69d"
  border-strong: "#514f4b"
  border-focus: "#7285bd"
  meaning-continuity: "#267b61"
  meaning-system: "#50649f"
  meaning-risk: "#a0567e"
  meaning-agency: "#8e6713"
  meaning-contested: "#41376d"
  meaning-critical: "#60221e"
  tint-continuity: "#b9efd9"
  tint-system: "#cbd5f0"
  tint-risk: "#f0cce1"
  tint-agency: "#e7c982"
  tint-contested: "#cbc4ed"
  tint-critical: "#f9e1de"
  orient-mint: "#b9efd9"
  orient-pink: "#f0cce1"
  orient-lilac: "#cbc4ed"
  orient-blue: "#cbd5f0"
  orient-ochre: "#e7c982"
  domain-bio: "#d56c53"
  domain-bio-ink: "#b74b32"
  domain-bio-tint: "#efd1c8"
  domain-inst: "#1f9a91"
  domain-inst-ink: "#437670"
  domain-inst-tint: "#c8dfda"
  domain-tech: "#7375b7"
  domain-tech-ink: "#6566ae"
  domain-tech-tint: "#d1d0e7"
  domain-culture: "#cd6a95"
  domain-culture-ink: "#ac4c78"
  domain-culture-tint: "#ecd0dc"

typography:
  serif:
    fontFamily: "'Iowan Old Style', 'Palatino Linotype', Palatino, Baskerville, Georgia, serif"
  sans:
    fontFamily: "Inter, ui-sans-serif, -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif"
  mono:
    fontFamily: "SFMono-Regular, Consolas, 'Liberation Mono', 'Courier New', monospace"

rounded:
  none: 0px
  tight: 4px
  small: 8px
  medium: 12px
  large: 22px
  pill: 999px

spacing:
  "000": 0px
  "050": 4px
  "100": 8px
  "150": 12px
  "200": 16px
  "300": 24px
  "400": 32px
  "600": 48px
  "800": 64px
  "1200": 96px
  "1600": 128px
---

<!-- Generated from design/xco.tokens.json by tools/build_tokens.py. Do not edit; edit the JSON and re-run. -->

# xCO design tokens, for design agents

Version 1.0.0, active, dated 2026-08-14. Palette: not stated

This file holds what the token source states, and nothing more. The xCO visual guide, filed in the xCO team wiki
as "xCO Visual Identity — Dusk Tritone", wins wherever the two differ.

## Overview

Register and theme are two different axes and were being conflated.

- **Register (authored):** AUTHORED. `paper` or `inverse`. A section-level rhetorical choice — inverse marks a move into the consequential, institutional, or terminal. The author sets it; the reader cannot.
- **Theme (the reader's):** ENVIRONMENTAL. light or dark. The reader's preference; the author cannot set it.
- **How they meet:** Inverse means maximal contrast against the CURRENT ground, not a fixed dark colour. In a light theme the inverse register is a dark band in a light document. In a dark theme it is a light band in a dark document. The rhetorical move — the ground flips under you — survives in both, which is what 'not a dark-mode proxy' was protecting.

## Colors

Ground and text:

| Token | Role |
|---|---|
| `{colors.surface-page}` (#f4f1e9) | — |
| `{colors.surface-raised}` (#fffffc) | — |
| `{colors.surface-quiet}` (#e9e5dc) | — |
| `{colors.surface-structural}` (#d7d2c8) | Divider band and disabled field. NOT a text surface — active text must sit on page, raised or quiet, which are the only three the contrast contract checks. |
| `{colors.text-primary}` (#20201e) | — |
| `{colors.text-secondary}` (#514f4b) | — |
| `{colors.text-muted}` (#686661) | — |
| `{colors.text-link}` (#50649f) | — |
| `{colors.text-critical}` (#60221e) | — |

Borders:

| Token | Role |
|---|---|
| `{colors.border-subtle}` (#d7d2c8) | Decorative only — 1.33:1. |
| `{colors.border-default}` (#aaa69d) | Decorative only — 2.15:1. An essential boundary must use border.strong. |
| `{colors.border-strong}` (#514f4b) | 4.72:1 — the only border token valid for an essential graphic. |
| `{colors.border-focus}` (#7285bd) | 3.20:1. |

The accent. 

| Token | Role |
|---|---|

Meaning colours. Declared semantic signal. Every one of these MUST ship with its text marker and its shape — see component.meaning. Measured limit: continuity and risk are dE 4.1 apart under deuteranopia.

| Token | Role |
|---|---|
| `{colors.meaning-continuity}` (#267b61) | — |
| `{colors.meaning-system}` (#50649f) | — |
| `{colors.meaning-risk}` (#a0567e) | — |
| `{colors.meaning-agency}` (#8e6713) | — |
| `{colors.meaning-contested}` (#41376d) | — |
| `{colors.meaning-critical}` (#60221e) | — |
| `{colors.tint-continuity}` (#b9efd9) | — |
| `{colors.tint-system}` (#cbd5f0) | — |
| `{colors.tint-risk}` (#f0cce1) | — |
| `{colors.tint-agency}` (#e7c982) | — |
| `{colors.tint-contested}` (#cbc4ed) | — |
| `{colors.tint-critical}` (#f9e1de) | — |

Orientation. Navigation and family only. Carries NO epistemic rank. Used as a wash with ink on top, never as a mark that must be seen against the page.

| Token | Role |
|---|---|
| `{colors.orient-mint}` (#b9efd9) | — |
| `{colors.orient-pink}` (#f0cce1) | — |
| `{colors.orient-lilac}` (#cbc4ed) | — |
| `{colors.orient-blue}` (#cbd5f0) | — |
| `{colors.orient-ochre}` (#e7c982) | — |

Domains. The four domains of the world from the computational identity code thesis — biophysical, institutional, technological, cultural. These are ORIENTATIONAL, not semantic: they say which part of the world a mark is about, and carry no epistemic rank. Keeping them here rather than in semantic.meaning is what stops the system having two competing colour taxonomies. Every value passes 3:1 on both grounds and each carries a shape, measured in the v2 extraction.

| Token | Role |
|---|---|
| `{colors.domain-bio}` (#d56c53) | — |
| `{colors.domain-bio-ink}` (#b74b32) | — |
| `{colors.domain-bio-tint}` (#efd1c8) | — |
| `{colors.domain-inst}` (#1f9a91) | — |
| `{colors.domain-inst-ink}` (#437670) | — |
| `{colors.domain-inst-tint}` (#c8dfda) | — |
| `{colors.domain-tech}` (#7375b7) | — |
| `{colors.domain-tech-ink}` (#6566ae) | — |
| `{colors.domain-tech-tint}` (#d1d0e7) | — |
| `{colors.domain-culture}` (#cd6a95) | — |
| `{colors.domain-culture-ink}` (#ac4c78) | — |
| `{colors.domain-culture-tint}` (#ecd0dc) | — |

The inverse register. Authored, not environmental. Values below are the INVERSE register's overrides; the paper register is the semantic layer above. Each register resolves in both themes — see $extensions.org.xco.registerModel.

| Token | Value | Role |
|---|---|---|
| surface.page | `#242421` | — |
| surface.raised | `#2c2c28` | — |
| surface.quiet | `#1c1c1a` | — |
| surface.structural | `#3a3a35` | — |
| text.primary | `#f6f3eb` | — |
| text.secondary | `#c7c4bb` | — |
| text.muted | `#9d9a92` | — |
| text.link | `#8292c0` | — |
| text.critical | `#d47a74` | — |
| border.subtle | `#3a3a35` | — |
| border.default | `#55554e` | — |
| border.strong | `#c7c4bb` | — |
| border.focus | `#8292c0` | — |
| meaning.continuity | `#309b79` | — |
| meaning.system | `#8292c0` | — |
| meaning.risk | `#b67799` | — |
| meaning.agency | `#b28218` | — |
| meaning.contested | `#8e82c0` | — |
| meaning.critical | `#d47a74` | — |
| tint.continuity | `#1d5e4a` | — |
| tint.system | `#3c4d78` | — |
| tint.risk | `#743e5b` | — |
| tint.agency | `#66490e` | — |
| tint.contested | `#332c56` | — |
| tint.critical | `#4a1a17` | — |

## Meaning needs a second channel

Colour never carries meaning alone. Each meaning ships with its text marker and its shape.

| Colour | Marker | Shape |
|---|---|---|
| `{colors.meaning-continuity}` (#267b61) | `CONTINUITY` | ring |
| `{colors.meaning-system}` (#50649f) | `SYSTEM` | square |
| `{colors.meaning-risk}` (#a0567e) | `RISK` | triangle |
| `{colors.meaning-critical}` (#60221e) | `CRITICAL` | triangle-filled |
| `{colors.meaning-agency}` (#8e6713) | `AGENCY` | diamond |
| `{colors.meaning-contested}` (#41376d) | `CONTESTED` | half |

How sure a claim is shows in the line style:

| Marker | Line |
|---|---|
| `OBSERVED` | solid |
| `REPORTED` | dashed |
| `INFERRED` | dotted |
| `ALLEGED` | dashed |
| `DIAGNOSED` | solid |
| `JUDGED` | double |
| `EVALUATED` | solid |
| `CONTESTED` | dotted |
| `UNKNOWN` | dotted |

Domains:

| Colour | Marker | Shape |
|---|---|---|
| `{colors.domain-bio}` (#d56c53) | `BIOPHYSICAL` | circle |
| `{colors.domain-inst}` (#1f9a91) | `INSTITUTIONAL` | square |
| `{colors.domain-tech}` (#7375b7) | `TECHNOLOGICAL` | triangle |
| `{colors.domain-culture}` (#cd6a95) | `CULTURAL` | diamond |

## Typography

Families, from `primitive.font.family`. Editorial serif. Iowan on macOS, Palatino on Windows, Georgia everywhere — no webfont, no CDN, no loading state.

| Family | Stack |
|---|---|
| serif | `"Iowan Old Style", "Palatino Linotype", Palatino, Baskerville, Georgia, serif` |
| sans | `Inter, ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI", "Helvetica Neue", Arial, sans-serif` |
| mono | `SFMono-Regular, Consolas, "Liberation Mono", "Courier New", monospace` |

- **Sizes:** 075 12px, 100 14px, 200 16px, 300 18px, 400 21px, 500 25px, 600 32px, 700 42px, 800 56px, 900 76px, 1000 104px
- **Line heights:** tight 0.94, display 1.02, heading 1.12, body 1.58, relaxed 1.72
- **Tracking:** tight -0.025rem, normal 0rem, label 0.08rem
- **Weights:** regular 400, medium 500

## Layout

- **Spacing:** 000 0px, 050 4px, 100 8px, 150 12px, 200 16px, 300 24px, 400 32px, 600 48px, 800 64px, 1200 96px, 1600 128px. Public compositional scale. The apparatus primitives 025/075/250/500/1000/2400 exist for hairlines and compact insets and are NOT a second scale.
- **Measures:** proseNarrow 620px, prose 760px, proseWide 900px, field 1120px, canvas 1440px, hitTarget 44px, header 64px, marginNote 240px
- **Breakpoints:** compact 620px, narrow 920px, wide 1240px, canvas 1440px

## Shapes

- **Corners:** none 0px, tight 4px, small 8px, medium 12px, large 22px, pill 999px
- **Strokes:** hairline 1px, emphasis 2px, focus 3px

## Motion

- **Durations:** instant 1ms, fast 160ms, standard 240ms, deliberate 420ms, enunciation 900ms, hold 1600ms
- **Easing:** standard `cubic-bezier(0.2, 0, 0, 1)`; enter `cubic-bezier(0.16, 1, 0.3, 1)`; exit `cubic-bezier(0.4, 0, 1, 1)`; linear `linear`
- **Reduced motion:** the generated CSS sets every motion duration to `instant` when the reader asks for less motion.

## Do's and Don'ts

Enforced by `tools/test_tokens.py`:

- Text on its ground: >= 4.5:1.
- Large text and essential graphical objects: >= 3:1.
- Every meaning token has a text marker AND a shape; colour is never the sole carrier.
- Every meaning and tint token resolves in BOTH registers and BOTH themes.
- No token may reference a webfont or any external URL.

From the token descriptions:

- `semantic.surface.structural`: Divider band and disabled field. NOT a text surface — active text must sit on page, raised or quiet, which are the only three the contrast contract checks.
- `semantic.border.default`: Decorative only — 2.15:1. An essential boundary must use border.strong.
- `semantic.orientation`: Navigation and family only. Carries NO epistemic rank. Used as a wash with ink on top, never as a mark that must be seen against the page.
- `primitive.space`: Public compositional scale. The apparatus primitives 025/075/250/500/1000/2400 exist for hairlines and compact insets and are NOT a second scale.

## Known Gaps

- Under deuteranopia, continuity and risk separate by only dE 4.1 — near-opposite meanings that are not tellable apart by hue. No re-hueing fixes this without abandoning the palette, so the shape channel and text marker are load-bearing rather than decorative. This is measured, not assumed.
- The tokens hold no logo, imagery, illustration, component looks or voice. Read the xCO visual guide for those.
- The font stacks use system fonts by rule: no webfonts. Read the guide for the licensed faces it names.
