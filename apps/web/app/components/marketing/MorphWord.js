'use client';

import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { reduced } from './Chrome';

/* "theirs", in the languages the product actually handles.
   The headline claims you will be heard in their language, so the word says it
   in those languages rather than naming them. */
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
 * Two things this has to get right, and the first version got neither:
 *
 *  - THE BOX NEVER CHANGES SIZE. An Arabic word is not the width of an English
 *    one, so the headline re-wrapped every 2.5 seconds. The widest variant is
 *    measured once, after the font loads, and the box is pinned to it.
 *  - THERE IS NEVER A HOLE. The outgoing word stays where it is, underneath,
 *    until the incoming letters have been placed - otherwise the line reads
 *    "Be heard in ." for a fifth of a second on every change.
 *
 * Hand-rolled rather than SplitText: that is a paid GSAP plugin, and splitting
 * a word into spans and staggering them is all we want from it.
 */
export default function MorphWord() {
  const boxRef = useRef(null);
  const probeRef = useRef(null);
  const inRef = useRef(null);
  const ghostTimer = useRef(0);
  const [i, setI] = useState(0);
  const [outgoing, setOutgoing] = useState(null);
  const [minW, setMinW] = useState(0);

  // Measure every variant once and keep the widest. Done after paint, and again
  // when the webfont finishes loading - measuring against the fallback font
  // gives a box that is wrong by the time Poppins arrives.
  useLayoutEffect(() => {
    const probe = probeRef.current;
    if (!probe) return;
    let done = false;

    const measure = () => {
      let w = 0;
      for (const word of WORDS) {
        probe.textContent = word.text;
        probe.setAttribute('lang', word.lang);
        w = Math.max(w, probe.getBoundingClientRect().width);
      }
      probe.textContent = '';
      if (!done) setMinW(Math.ceil(w));
    };

    measure();
    if (document.fonts?.ready) document.fonts.ready.then(measure).catch(() => {});
    return () => { done = true; };
  }, []);

  useEffect(() => {
    const t = setInterval(() => {
      setI((n) => {
        setOutgoing(WORDS[n]);           // hold the old one until the new lands
        return (n + 1) % WORDS.length;
      });
    }, HOLD);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    const el = inRef.current;
    if (!el) return;
    if (reduced()) { setOutgoing(null); return; }
    let killed = false;

    (async () => {
      const mod = await import('gsap');
      if (killed) return;
      const gsap = mod.gsap || mod.default;
      const letters = el.querySelectorAll('span');
      const ghost = el.parentElement.querySelector('.mkMorphOut');

      // The two words are stacked in the same box, so they must not both be
      // legible at once: two scripts at half opacity read as a rendering fault,
      // which is what showed up when the outgoing word lingered for 0.3s. The
      // old word leaves over 0.18s and the new one starts 0.14s in, so the
      // overlap is a few frames and the box is never empty.
      if (ghost) {
        gsap.to(ghost, {
          opacity: 0, duration: 0.18, ease: 'power2.in',
          onComplete: () => setOutgoing(null),
        });
        // Belt and braces: if that tween is ever interrupted, the old word must
        // not be left stacked behind the new one for the rest of the session.
        clearTimeout(ghostTimer.current);
        ghostTimer.current = setTimeout(() => setOutgoing(null), 500);
      }
      gsap.fromTo(letters,
        { rotateX: -90, opacity: 0, y: '0.2em' },
        {
          rotateX: 0, opacity: 1, y: 0, duration: 0.4, ease: 'power3.out',
          stagger: 0.03, delay: ghost ? 0.14 : 0,
        });
    })();

    return () => { killed = true; clearTimeout(ghostTimer.current); };
    // outgoing deliberately not a dependency: it is cleared by this effect.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [i]);

  const w = WORDS[i];
  return (
    <span className="mkMorph" style={minW ? { minWidth: `${minW}px` } : undefined}>
      <span className="mkMorphProbe" ref={probeRef} aria-hidden="true" />
      {outgoing ? (
        <span className="mkMorphOut" lang={outgoing.lang} dir={outgoing.dir} aria-hidden="true">
          {outgoing.text}
        </span>
      ) : null}
      {/* Holds the line box to the Latin metrics; never seen. */}
      <span className="mkMorphRule" aria-hidden="true">theirs</span>
      <span className="mkMorphInk" lang={w.lang} dir={w.dir} ref={inRef}
            style={{ transformStyle: 'preserve-3d' }}>
        {/* Keyed by index so React rebuilds the spans on every word, which is
            what gives the next one something to animate in. */}
        {Array.from(w.text).map((ch, n) => (
          <span key={`${i}-${n}`}>{ch === ' ' ? ' ' : ch}</span>
        ))}
        {/* The full stop belongs to the word, not to the reserved box: left in
            the headline it sat at the far edge of the widest variant with a
            hole in front of it, and read as a typo. */}
        <span className="mkMorphDot">.</span>
      </span>

    </span>
  );
}
