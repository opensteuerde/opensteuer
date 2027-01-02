# Design direction (22.12.2026)

Owner feedback on four rounds: too childish, then clean but dull and like any other tool, then recognisable but
monotonous, because green ground, green cards and green icons made every step look like the one before. This document
overrides older statements in `e2d-guided-flow.md`.

## Idea

People keep their tax papers in a binder with coloured register tabs. opensteuer does the same: every area of life has
one strong colour of its own, and a step stands on the colour of its area. Moving on changes the colour, so progress is
felt. Everything around it is neutral paper and black ink. The highlighter marks what was chosen and what comes out,
nothing else is yellow.

- One question per screen, one main action, one tip. What does not help to answer is not on the screen.
- Text is short: a title, at most one line below it. Explanations open on request.
- A result stands on a sheet that is marked as a whole. While it is open, the sheet is black.

## Tokens (`web/src/tokens.css`, the only place with raw colours, sizes and radii)

- Type: Schibsted Grotesk variable, self-hosted (OFL). Large, tight headings; 16 to 17 px for everything to read,
  never below 14 px. Amounts use proportional figures: tabular punctuation looked like a typewriter.
- Colour: neutral `--ground` and `--page`, black `--ink` also for the main action, highlighter `--marker` with dark ink
  on it. Register tabs `--tab-*`, all dark enough for white text; `data-tab="<group>"` on an element sets `--tab`,
  `--tab-ink`, `--tab-soft` and `--tab-deep` for everything inside. Never pick a tab colour for decoration alone and
  never carry meaning by the colour only: the name of the area always stands with it. Orange only for "missing", red
  only for errors, green `--good` only for "done". Dark mode through the same tokens; tabs and highlighter stay.
- Radius 10 for controls, 16 for cards, 28 for the result sheet, pills for buttons. Shadow only for things that float.
- Controls at least 44 px high. The focus ring appears for keyboard navigation only.
- Motion 120 to 260 ms, only as the answer to an action. None with reduced motion.

## Pictures

One large picture per area of life (`web/src/ui/Picture.tsx`): an everyday thing in flat shapes, no faces, no figures
acting. White paper, black, three tones of the register tab and exactly one idea in yellow, the highlighter: the line on
the slip, the light in the window. They stand on the lower edge of the coloured panel; on a phone only at the first step
of an area, and on the landing page at the topics. Decoration only (`aria-hidden`), left out when the panel is low. The
overview has none: there the figures count. Own drawings, no stock material.

Small pictures of the same family (`web/src/ui/Thing.tsx`, 160 x 120) stand on every topic tile and on the picture walls
(`e5a-picture-walls.md`): one thing each, on the soft tone of the tab, recognisable at 60 px, again exactly one yellow
idea. A new topic needs its picture (`topicThings.ts`, checked by a test). What was chosen turns yellow as a whole.

### People

On the public site groups of people are shown as people (`web/src/ui/Person.tsx`, 320 x 320): grown-ups from the waist up,
with the things of their work, flat and in the tones of the tab. They stand on the lower edge of a colour, never in the air.
Skin and hair come from the tokens and differ from person to person. A new group page needs its person (checked by a test).
The same faces ask the frequent questions; answers stand open, nothing has to be unfolded. Inside the program it stays with
things: there the person is the one in front of the screen.

## Icons

Own set (`web/src/ui/icons.ts`, shown at `/icons.html` under `pnpm dev`): a grid of 20, one line with round ends, and one
solid part in each picture, the same idea as the yellow part of the large ones. Thicker at 16 than at 22 px, so they
carry the weight of the words beside them. A new icon is looked at in 16 and 20 px next to the others.

## Batzi

The face of the help, not of the product: a small mark at the tip and at "Frag Batzi". He blinks and glances.

## Surfaces

1. Landing page `/`: the first screen stands on one tab; the visitor taps what applies and sees a real amount change. The amounts are computed by the
   engine and checked by a test (`web/src/landing/demo.json`). Then the three steps play while scrolling
   (`Story.tsx`), open source with one amount from the bill over the open rule to the tax, what many forget (amounts in
   `forgotten.json`, checked by a test), who it is for, data, questions. Motion follows the scroll position and always
   explains something; where the data lies has a switch that pulls the plug (`Vault.tsx`); with reduced motion or without a script everything stands in its final state. No invented reviews, user counts or refund promises, no claim to submit to ELSTER.
2. Dashboard `/uebersicht`: the result, or what is missing and the way there; topics with their tab, state and amount; the largest
   deductions. The whole calculation is folded away. The years of the case change in the head.
   People `/personen`: one block per person or couple on open ground, name in the margin, years as lines of one sheet. The
   mark with the initials is black, because a tab colour stands for an area.
3. Guided flow: from 1024 px the question and the tip stand on the tab at the left, the answers on paper beside it. On a
   phone the tab is the head of the page and the tip follows the answers. The frame reduces to the section, a progress line and the amount so far. The section opens the list of
   all topics. The check list after a change of year covers all areas, so it stands on neutral ground. Answers that contradict each other are explained at the question that caused them.
4. Shell: one bar at the top; on a phone the pages move to the bottom edge.
5. This device `/geraet` (browser edition only): backup, restore, erase; the safe on the tab. The overview has one quiet line
   below the result while changes have no backup. The program loads behind the landing page; elsewhere a bar shows how far it is.

## Checks

360, 768, 1280 and 1920 px, light and dark, axe clean, keyboard only, reduced motion. Texts: short, factual, du-form,
no exclamation marks, no filler headline.

## Folded

`ui/Fold.tsx` is the only way to fold something, and only for long lists: a full row with a clear label, a line that says
what is in it, and the own chevron that turns. `inside` makes it a row of the card around it. A short explanation stands on
the page in one line instead. Text that works as a button looks like one (`ui-button--link` is a small tinted button);
underlined words are links within a sentence.

## Introduction

`/einfuehrung` (web/src/intro) comes once per device before the first question, before the disclaimer, and only without a
case: `IntroGate`. Whether it was seen is `opensteuer.intro` in the store of the browser, so nothing about it is sent. Five
screens in a row that snaps, each in the colour of a register tab; arrow keys, buttons, dots and a swipe do the same.
The parts of a drawing come in when their screen is in front. The footer leads back to it. The figures about refunds come
from the Statistisches Bundesamt and name their year; whoever changes them reads the page named in `intro/texts.ts`.

## First questions

`pages/Start.tsx` and web/src/start: one question per screen, the question on the colour, the answer on paper. Every answer
appears at once on the index card (`start/Card.tsx`), which only repeats what was said. Taking over another year comes before
the years as soon as there is somebody to take over from; without a case a saved file can be opened there. The question
about earlier years takes its years and dates from `useEarlierYears` and is stored in `interview.filed_years`; left open,
nothing is stored. No number of minutes is promised, the count of questions is real.
