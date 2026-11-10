# Field Atlas — the house style

Field Atlas is the studio's own long-form language. It is not a clone of The War
Index or Zachary Huang. It borrows one useful idea from each — clarity of system,
and clarity of explanation — then turns both into a repeatable visual grammar we
can produce locally.

> **Every system is a landscape. We map it.**

## The visual grammar

A Field Atlas episode is built from **plates**, not a slideshow of stills.

1. **Terrain plate** — a wide cinematic still: a port, mountain pass, data hall,
   laboratory, stepwell, factory floor. This establishes scale and mood.
2. **Cutaway / diagram plate** — a closer, more schematic still with a translucent
   field grid and a `PLATE INDEX` panel. Callouts name the parts, forces, ranges or
   trade-offs.
3. **Route plate** — a map or infrastructure image with a highlighted flow: rail,
   fuel, water, information, money, migration.
4. **Index plate** — a deliberate pause with 2–4 facts, a named trade-off and one
   consequence.

The recurring signatures:

- `FIELD ATLAS` and `PLATE 01` in the top corners
- faint survey grid
- chapter cards in serif type with a mono chapter number
- a restrained gold accent for the index and callouts
- one dominant voice, no presenter, no stock-people
- two plates per chapter, not one reused image
- one optional short LTX hero clip on the cold open

## The narrative grammar

```
cold open        a specific anomaly, failure or humiliation
the map          show the system as a landscape
the mechanism    solve the first engineering / logical problem
the cost         what the system trades away
the turn         the moment the old arrangement stops working
the consequence  what the system makes normal
the index        3 takeaways and one open question
```

Chapter names should sound like story beats, not textbook headings:
`The Narrow Place`, `The Route Behind the Front`, `The Wall`, `What the Map Hides`.
Not `Context`, `Mechanism 1`, `Conclusion`.

## Three subject lanes, one language

| Lane | Channels | Subject engine | Primary visual |
|---|---|---|---|
| **Atlas System** | The War Ledger, The Machine Room | One machine, weapon, infrastructure or defense system | cutaway, exploded view, part labels, test-range |
| **Atlas Idea** | First Principles | One hard scientific or technical idea | formula, code, diagram, worked example |
| **Atlas Archive** | Bharat Atlas, The Long Arc, Before It Existed | One event, place, civilisation or everyday object | archive plate, map, route, object study |

## What makes it ours

- **Not weapon worship.** Atlas System explains the system and its trade-offs; it
  does not turn hardware into a personality.
- **Not a screen tutorial.** Atlas Idea uses diagrams and formulas, but still has
  cinematic pacing and a voice.
- **Not generic AI documentary.** Every episode has a system map, a named
  constraint and a visible index. The viewer should be able to describe the
  system after one watch.
- **Not a copied trend.** We use our own titles and chapter language.

## Titles and thumbnails

Title patterns:

- `[System]: The system behind [consequence]`
- `The Mechanism Behind [Concept]`
- `[Place]: What the map hides`
- `Before [thing] existed`

Thumbnail rules:

- one object, structure or map — not a collage
- one short phrase, maximum four words
- high contrast, no face, no fake archival stamp
- `FIELD ATLAS` or a plate number as a small mark

## Production rules

- 12–20 minutes for Atlas System and Atlas Archive
- 20–35 minutes for Atlas Idea
- 6 chapters, 24–36 scenes
- 2 stills per chapter; 1 optional LTX hero clip
- callouts on the diagram/cutaway plates; images themselves are unlabelled
- no text, labels, code or UI inside generated images; the renderer owns all type
- male narrator, restrained score, no whoosh spam
- render at 1920×1080, CRF 21 for long-form
- no fabricated numbers; unverified means qualitative

The templates are:

- `templates/atlas_system.json`
- `templates/atlas_idea.json`
- `templates/documentary.json` (`atlas_archive` style)
