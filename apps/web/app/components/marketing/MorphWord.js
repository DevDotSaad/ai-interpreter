'use client';

import { useEffect, useRef, useState } from 'react';
import { reduced } from './Chrome';

/* "theirs", in the languages the product actually handles.
   The headline claims you will be heard in their language, so the word says it
   in those languages rather than naming them. Arabic and Hindi are here because
   their glyphs look nothing like the Latin ones - that is the point of the
   demo, and it is why the word is measured rather than trusted to fit. */
export const WORDS = [
  { text: 'theirs', lang: 'en', dir: 'ltr' },
  { text: 'la leur', lang: 'fr', dir: 'ltr' },
  { text: 'la suya', lang: 'es', dir: 'ltr' },
  { text: 'لغتهم', lang: 'ar', dir: 'rtl' },
  { text: 'उनकी', lang: 'hi', dir: 'ltr' },
];

const HOLD = 2500;

/**
 * Letter-flip morph, one word into the next.
 *
 * Hand-rolled rather than SplitText: that is a paid GSAP plugin, and splitting a
 * word into spans and staggering them is the whole of what we need from it.
 *
 * Under reduced motion the word still cycles - the headline would lose its point
 * otherwise - but it swaps rather than animating, which is the distinction the
 * setting is actually asking for.
 */
export default function MorphWord() {
  const ref = useRef(null);
  const [i, setI] = useState(0);

  // Cycling works with or without motion; only the transition differs.
  useEffect(() => {
    const t = setInterval(() => setI((n) => (n + 1) % WORDS.length), HOLD);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    const el = ref.current;
    if (!el || reduced()) return;
    let killed = false;

    (async () => {
      const mod = await import('gsap');
      if (killed) return;
      const gsap = mod.gsap || mod.default;
      const letters = el.querySelectorAll('span');
      gsap.fromTo(letters,
        { rotateX: -90, opacity: 0, y: '0.22em' },
        { rotateX: 0, opacity: 1, y: 0, duration: 0.44, ease: 'power3.out', stagger: 0.035 });
    })();

    return () => { killed = true; };
  }, [i]);

  const w = WORDS[i];
  return (
    <span className="mkMorph" lang={w.lang} dir={w.dir} ref={ref}
          style={{ transformStyle: 'preserve-3d' }}>
      {/* Keyed by index so React rebuilds the spans on every word, which is what
          gives the next one something to animate in. */}
      {Array.from(w.text).map((ch, n) => (
        <span key={`${i}-${n}`}>{ch === ' ' ? ' ' : ch}</span>
      ))}
    </span>
  );
}
