# Prototype

Mobile web prototype (4 screens) — **live demo: https://claude.ai/artifact/1Kq4vF2paNk7KpJb7SiPoG**

1. **Onboarding** — pick a purpose (studying / chatting), must-have conditions and a priority order.
2. **Home** — saved default conditions, with “apply to this search only” vs “save as default” and undo.
3. **Map + TOP 3** — ranked cafes grouped into *Meets your conditions* / *Check before you go*,
   each with a one-line reason and a representative review sentence.
4. **Cafe detail** — per-attribute verdict, number of supporting reviews, “unknown” and “mixed”
   shown explicitly, and condition-specific notes (e.g. “quiet at lunchtime”) kept separate.

The scoring engine was ported to JavaScript and checked to give the same rankings as the
Python engine. The prototype runs on precomputed judgments (no live LLM calls) and the map is schematic.
