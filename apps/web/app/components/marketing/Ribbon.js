'use client';

import { useEffect, useRef, useState } from 'react';
import { reduced } from './Chrome';
import { LATENCY } from '../../../lib/measured';

/**
 * How long the wait is, on one machine - as a chain, not a timeline.
 *
 * It was a line with three marks on it. 2.9s and 3.2s are a tenth of the track
 * apart, so two of the three labels sat on top of each other and the layout
 * spent its effort pulling them off each other. A chain carries the same two
 * facts without having to be to scale: three equal steps, and the interval
 * written on the link between them.
 *
 * Every figure comes from lib/measured.js, which records which runs it read
 * them off. This file computes nothing except the gap between two of them, and
 * rounds only for display.
 */
const STEPS = ['Speaker stops', 'Caption appears', 'Voice plays'];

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

  // the two intervals, from the two measured points
  const gaps = [LATENCY.caption, LATENCY.voice - LATENCY.caption]
    .map((s) => `${s.toFixed(1)} s`);

  return (
    <figure className={`mkChain${run ? ' go' : ''}`} ref={ref}>
      <ol>
        {STEPS.map((label, i) => (
          <li key={label} style={{ '--i': i }}>
            {i > 0 ? (
              <span className="link" aria-hidden="true">
                <b>{gaps[i - 1]}</b>
                <i />
              </span>
            ) : null}
            <span className="pill">{label}</span>
          </li>
        ))}
      </ol>
      <figcaption>{LATENCY.note}</figcaption>
    </figure>
  );
}
