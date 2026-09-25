# ADR 0005 — Conversation minutes are `session_seconds`; `billable_seconds` stays internal

- **Status:** Accepted
- **Date:** 2026-09-26
- **PRD refs:** §10 (dashboard pages), §12 (pricing), §23 (`usage_records`)
- **Supersedes nothing; extends** [ADR 0004](0004-usage-and-auth.md)

## Context

`usage_records` carries two durations per session, and ADR 0004 chose to bill
the second one:

| column | what it is | measured on a real session |
|---|---|---|
| `session_seconds` | wall clock — how long the call ran | **79.834** |
| `billable_seconds` | audio actually transcribed and translated | **1.78** |

That 45× gap is not an anomaly, it is the normal shape of a conversation: most
of a call is the other person talking, thinking, or silence.

PRD §12 is explicit that customers are sold something simpler than what the
system measures:

> Customers should see simple conversation minutes. Internally, the system
> tracks actual STT, translation and TTS usage by direction/provider.

## Decision

**Every customer-facing figure is `session_seconds`, presented as conversation
minutes.** Dashboard, usage, plan limits, "minutes left this month" — all of it.

**`billable_seconds` never appears in a customer-facing view.** It is the cost
number, for admin and margin analysis.

### Why not bill what we meter

A 79-second call is one minute to the person who was on it. Showing them "0.03
minutes" would be unrecognisable, and an allowance denominated that way would
be impossible to reason about — "300 minutes" would buy something between five
hours and five days depending on how talkative the other party was.

The reverse mistake is worse: metering wall clock would charge for silence, and
for someone who leaves the overlay running all day. ADR 0004 already rejected
that, and this ADR does not reopen it. The two numbers do different jobs:

- **`session_seconds` is the unit of value.** It is what the customer
  experienced and what a plan limit is denominated in.
- **`billable_seconds` is the unit of cost.** It is what drives spend the
  moment any cloud provider enters the path, and what a margin calculation
  needs.

Keeping both in the same row is what makes it possible to price the first
against the second later, which is exactly what §12 says has to happen before
launch.

## Consequences

- A customer can check the dashboard against their own calendar and the numbers
  agree. That is the whole test.
- Margin analysis is a query away, not a schema migration away.
- When cloud routing arrives, `estimated_cost` accumulates against
  `billable_seconds` while the customer keeps seeing minutes. Nothing in the
  customer-facing story changes.

## Known gaps, recorded rather than papered over

**There is no plan or subscription table.** Every account is treated as Free
(PRD §12: $0, ~30 conversation minutes/month) because nothing stores a choice.
`lib/plans.js` holds the four plans from §12 verbatim; `DEFAULT_PLAN` is the
single place that assumption lives. `/billing` will need a `subscriptions`
table, a Stripe customer id, and a webhook before any of this gates anything.

**Free versus Personal gates nothing today**, and that is accepted for now.
Every plan in §12 is denominated in *cloud* minutes, and this stack is fully
local at zero marginal cost (ADR 0003) — so under the PRD's own rule that local
"can be more generous", local minutes are effectively unlimited. The dashboard
still shows the Free allowance and turns the meter red past it, because a limit
nobody enforces is still the number the customer was told. It simply does not
stop anything yet.

**The overlay does not know about plans at all.** It meters and syncs; it never
refuses to run. Enforcement, if it ever exists, belongs on the server where the
count is, not in a client the user controls.
