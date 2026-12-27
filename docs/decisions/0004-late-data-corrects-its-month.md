# Late data corrects the month it belongs to

## Context and Problem Statement

A month closes at the end of day 10 of the next month. A late or corrected file can arrive after that day. Where does
the correction count?

## Considered Options

* Correct the month that the data belongs to, and show the change
* Freeze the closed month and book the correction in the open month

## Decision Outcome

Chosen option: "Correct the month that the data belongs to", so that each month has its best known number. The report
shows net sales at close, net sales now and the change between them. In the fictitious example, March is 2,673.20 at
close and 2,656.80 now, a change of −16.40.

A return is different: it always counts in the month when it is posted. See the
[closed month](../definitions.md#closed-month) and [month rule](../definitions.md#month-rule) definitions.

* Freezing the closed month is rejected. The closed month then stays wrong, and the open month shows an amount that
  does not belong to it.

### Consequences

* Good, because the change after close stays visible next to the corrected number.
* Bad, because the number of a closed month can still change after someone has read it.
