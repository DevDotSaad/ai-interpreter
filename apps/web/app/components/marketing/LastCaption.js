'use client';

import { useEffect, useState } from 'react';
import { reduced } from './Chrome';
import { CAPTION_PAIRS } from '../../../lib/content';

/**
 * One line above the footer: the last thing the call said.
 *
 * A fade, not a marquee. Moving text at the bottom of a long page is a thing to
 * look away from; this holds each pair long enough to read and then goes.
 */
const PAIRS = CAPTION_PAIRS.slice(0, 4);
const HOLD_MS = 4000;
const FADE_MS = 600;

export default function LastCaption() {
  const [i, setI] = useState(0);
  const [shown, setShown] = useState(true);

  useEffect(() => {
    if (reduced()) return;
    let dead = false;
    const timers = [];
    const wait = (ms) => new Promise((r) => timers.push(setTimeout(r, ms)));
    (async () => {
      for (;;) {
        await wait(HOLD_MS);
        if (dead) return;
        setShown(false);
        await wait(FADE_MS);
        if (dead) return;
        setI((n) => (n + 1) % PAIRS.length);
        setShown(true);
      }
    })();
    return () => { dead = true; timers.forEach(clearTimeout); };
  }, []);

  const [en, fr] = PAIRS[i];
  return (
    <div className="mkLastCaption" aria-label="A line from a call">
      <p className={`pair${shown ? ' in' : ''}`}>
        <span className="or">{fr}</span>
        <span className="tr">{en}</span>
      </p>
    </div>
  );
}
