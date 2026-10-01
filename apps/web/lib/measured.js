/**
 * The only measured numbers on the marketing site.
 *
 * They are here, once, so that nothing in a component can quietly invent one.
 * Everything else that looks like a figure on this site is a label.
 *
 * SOURCE: bench/RESULTS-two-way.md, the two headphone runs (headphonesA and
 * headphonesB), on one Windows laptop:
 *
 *     audible latency median ms   3097   3274
 *       of which pipeline         2689   3028
 *       of which cable wait          0      0
 *
 * The median across those two runs: 2858.5 ms to the caption, 3185.5 ms to the
 * voice. Rounded to one decimal, 2.9 s and 3.2 s.
 *
 * DIRECTION. These measure the end of an ENGLISH sentence to French audible on
 * the cable - the outgoing half. There is no measured figure for the incoming
 * half anywhere in the bench results: incoming captions were counted, never
 * timed. So the ribbon says English to French, which is what was measured,
 * rather than French to English, which was not.
 */
export const LATENCY = {
  /* seconds after the speaker stops */
  caption: 2.9,
  voice: 3.2,
  pair: 'English → French',
  note: 'Measured on one Windows laptop, English → French. Your machine will differ.',
  source: 'bench/RESULTS-two-way.md, headphones runs A and B',
};

export const TICKS = [
  { at: 0, label: 'they stop speaking' },
  { at: LATENCY.caption, label: 'caption appears' },
  { at: LATENCY.voice, label: 'voice plays' },
];
