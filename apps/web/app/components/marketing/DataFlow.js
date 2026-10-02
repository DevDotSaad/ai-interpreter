'use client';

import { useEffect, useRef, useState } from 'react';
import { reduced } from './Chrome';

/**
 * What goes where, as a strip under the laptop.
 *
 * It sits below the machine it is describing, narrow enough to read as a
 * caption on that machine rather than as a second illustration competing with
 * it. Solid cyan is the path your voice takes and it never leaves the laptop
 * box. The one line that does leave is dotted and grey and carries two words.
 */
const STAGES = ['Listen', 'Transcribe', 'Translate', 'Speak'];

export default function DataFlow() {
  const ref = useRef(null);
  const [lit, setLit] = useState(reduced() ? 99 : -1);

  useEffect(() => {
    const el = ref.current;
    if (!el || reduced()) return;
    let dead = false;
    const timers = [];
    const io = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting) return;
      io.unobserve(el);
      [0, 1, 2, 3].forEach((k) => {
        timers.push(setTimeout(() => { if (!dead) setLit(k); }, 240 + k * 380));
      });
    }, { rootMargin: '0px 0px -12% 0px', threshold: 0.3 });
    io.observe(el);
    return () => { dead = true; io.disconnect(); timers.forEach(clearTimeout); };
  }, []);

  const on = (k) => (lit >= k ? ' on' : '');

  return (
    <div className="mkFlow" ref={ref}>
      <div className="row">
        <span className={`fN${on(0)}`}>Mic + call audio</span>
        <span className={`fA${on(0)}`} aria-hidden="true" />

        <span className={`fBox${on(1)}`}>
          <b>Your laptop</b>
          <span className="st">
            {STAGES.map((s, k) => (
              <i key={s} className={lit >= 1 ? 'on' : ''} style={{ '--k': k }}>{s}</i>
            ))}
          </span>
        </span>

        <span className={`fA${on(2)}`} aria-hidden="true" />
        <span className={`fN${on(2)}`}>Virtual cable</span>
        <span className={`fA${on(3)}`} aria-hidden="true" />
        <span className={`fN${on(3)}`}>Call</span>
      </div>

      {/* What leaves, and what does not - one line each, aligned. */}
      <dl className={`branch${on(3)}`}>
        <div>
          <dt><span className="dots" aria-hidden="true" />Server</dt>
          <dd>minutes · language pair</dd>
        </div>
        <div>
          <dt className="no">Never sent</dt>
          <dd className="no">audio · the text of the call</dd>
        </div>
      </dl>
    </div>
  );
}
