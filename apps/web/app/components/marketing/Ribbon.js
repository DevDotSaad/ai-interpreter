'use client';

import { useEffect, useRef, useState } from 'react';
import { reduced } from './Chrome';
import { LATENCY, TICKS } from '../../../lib/measured';

/**
 * How long the wait actually is, on one machine.
 *
 * Every number in here comes from lib/measured.js, which reads them off the
 * bench results and records which runs they came from. Nothing is written in
 * this file, and the component cannot round or adjust them - it only places
 * them along a line.
 *
 * Seconds to one decimal, and nothing else: milliseconds would imply a
 * precision two runs on one laptop do not have.
 */
export default function Ribbon() {
  const ref = useRef(null);
  const [run, setRun] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (reduced()) { setRun(true); return; }
    const io = new IntersectionObserver(([e]) => {
      if (e.isIntersecting) { setRun(true); io.unobserve(el); }
    }, { rootMargin: '0px 0px -20% 0px', threshold: 0.4 });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  const span = LATENCY.voice;                     // the ribbon ends at the voice
  const pct = (s) => `${(s / span) * 100}%`;

  return (
    <figure className={`mkRibbon${run ? ' go' : ''}`} ref={ref}>
      <div className="track">
        <span className="fill" />
        {!reduced() ? <span className="dot" aria-hidden="true" /> : null}
        {TICKS.map((t, k) => (
          <span className={`tick t${k}`} key={t.label} style={{ left: pct(t.at) }}>
            <i />
            <b>{t.at.toFixed(1)}s</b>
            <em>{t.label}</em>
          </span>
        ))}
      </div>
      <figcaption>{LATENCY.note}</figcaption>
    </figure>
  );
}
