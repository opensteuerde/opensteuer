# E5a Picture walls: assisted inputs

People do not know what a form line contains ("Haftpflicht, Unfall, Risikoleben"), but they know what they have. On five
steps (`other_insurance`, `work_costs`, `services`, `craftsmen`, `illness`) a wall of pictures comes first: tap everything
that applies. Only then one line per chosen thing asks for its amount, per month or per year. Things that never count
(household contents, a suit, material) are on the wall as well and say so when tapped; this answers the question before it
is asked.

- `web/src/flow/picks.ts` holds the walls and the sums, `PickWall.tsx` the two halves of the step, `web/src/ui/Thing.tsx`
  the pictures. A picture disappears when its question does not exist in the year.
- The facts stay what they were: one amount per form line. The parts are remembered in `interview.picks` and are shown
  again only while they add up to the stored amount; otherwise the amount stands there as one line without a name.
- An item without an amount stops the step; "Noch etwas auswählen" opens the wall again.
- The flat fee for the salary account is chosen from the start, visibly and one tap away from gone.

## Washing work clothes

`POST /laundry` multiplies loads per week, weeks and kilograms per load by the cost per kilogram of the consumer
associations (`regeln/<year>/laundry.yaml`), which the courts accept as an estimate (BFH 29.06.1993, VI R 53/92;
FG Köln 20.12.2012, 11 K 2001/11). The judgment prints the column for two people; the other columns were read in a reprint
and stay `checked: false`. Kilograms per load and 44 weeks are assumptions the person sees and can change.
