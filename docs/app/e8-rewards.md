# One page for the whole year, and what the answers brought

People want to be done quickly and to get back as much as possible. Three things serve that: fewer pages, a result that
answers every entry, and an honest account at the end.

## The whole year on one page

`web/src/year/`, address `/fall/<id>/jahr`. After the first questions everybody lands here. The page has the tiles of all
areas: the common ones as pictures, the others folded by area. One sentence ticks them too ("Ich pendle, war im Homeoffice
und habe gespendet"), typed or said in the conversation.

- `read.ts` finds tiles by fixed words. No model, and nothing leaves the device. What is denied ("nie im Homeoffice") is not
  ticked. The person sees every tick before anything is stored; a sentence that was only typed is taken first.
- Saving answers every area at once (`yearChanges`, built from the same `groupChanges` as the page of one area). Only the
  questions about chosen tiles are left.
- Some tiles depend on others, such as those about abroad. The page works out the areas again with every tick.
- With two people each has a list; what belongs to both comes last.
- "Lieber einzeln durchgehen" leads to one page for each area as before.

## More for the person can be seen and felt

- When an answer raises the refund, a marked note says how much, and a phone gives a short pulse (`gain` in
  `web/src/haptics.ts`, `native/App/Features/Haptics.swift`). Less is said without colour or pulse.
- The amount in the bar waits for the new calculation. Before, the result of the old answers stood there for a moment and
  could look like a gain (`settled` in `web/src/useCase.ts`).
- A finished area is named once at the bottom.

## Saving tips one at a time

On the way to the first result the tips come as cards, six at most, those that bring something first: "Passt" or "Passt
nicht". The page "Sparen" itself still opens with the list (`web/src/savings/Round.tsx`).

## The receipt

`GET /assessments/{id}/earned` (`pakete/app/src/opensteuer_app/earned.py`) says what the answers about expenses brought,
by area. The case is calculated again without them, one topic after the other; each step starts where the last one ended,
so the lines add up to the total exactly.

- Only topics that lower the tax count. Income, benefits and tax paid in advance are no achievement.
- An answer that others depend on, or one that costs money, stays in and is not named.
- Within an area the order matters: work costs up to the lump sum everybody gets bring nothing. That is why the receipt has
  one amount for each area and none for a single topic.

The first time a refund is shown, the amount counts up and the lines appear one after the other. Whoever has to pay sees the
amount at once. With reduced motion nothing moves.
