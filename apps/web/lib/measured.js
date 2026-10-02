/**
 * The only measured numbers on the marketing site.
 *
 * They live here, once, so nothing in a component can quietly invent one.
 * Everything else on this site that looks like a figure is a label.
 *
 * SOURCE: two French/English headphone runs on one Windows laptop, machine
 * otherwise idle, 2026-10-03 — bench/RESULTS-two-way.md, "the clean re-run".
 * Both directions ran at once, so the two entries below come from the same two
 * recordings.
 *
 *     outgoing (you -> them)   pipeline 2417 / 3295 ms   audible 2626 / 3572 ms
 *     incoming (them -> you)   caption  2555 / 2664 ms   voice   3142 / 3404 ms
 *
 * The median of each pair, to one decimal in seconds, is what is published.
 * Seconds, never milliseconds: two runs on one laptop do not support the
 * precision a millisecond implies.
 *
 * WHY THERE ARE TWO. Until this run only the outgoing direction had ever been
 * timed - incoming captions were counted and never clocked - so the site showed
 * an English->French figure under a section about hearing French. The pipeline
 * now records the incoming caption and the incoming voice separately and both
 * directions are published under the moment they belong to.
 */
export const OUTGOING = {
  caption: 2.9,          // you stop speaking -> your words are translated
  voice: 3.1,            // -> the far end hears it
  pair: 'English → French',
  first: 'You stop speaking',
  note: 'Measured on one Windows laptop, English → French. Your machine will differ.',
};

export const INCOMING = {
  caption: 2.6,          // they stop speaking -> the caption is ready
  voice: 3.3,            // -> it is read aloud to you
  pair: 'French → English',
  first: 'They stop speaking',
  note: 'Measured on one Windows laptop, French → English. Your machine will differ.',
};

/* The old single export, kept pointing at the outgoing figures so nothing that
   still imports it silently changes meaning. */
export const LATENCY = OUTGOING;
