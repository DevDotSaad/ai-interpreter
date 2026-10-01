'use client';

import { useEffect, useRef, useState } from 'react';
import { reduced } from './Chrome';

/**
 * What goes where, drawn.
 *
 * The privacy page says it in three lists; this says the same thing in one
 * picture, because "nothing leaves this machine" is the claim people check
 * hardest. Solid cyan is the path your voice takes and it never leaves the
 * laptop box. The one line that does leave is dotted, grey, and carries two
 * labels - minutes and language pair - with the audio and text icons struck
 * through beside it.
 */
const STEPS = ['Listen', 'Transcribe', 'Translate', 'Speak'];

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
      // once, in order, then it stays lit
      [0, 1, 2, 3].forEach((k) => {
        timers.push(setTimeout(() => { if (!dead) setLit(k); }, 260 + k * 420));
      });
    }, { rootMargin: '0px 0px -15% 0px', threshold: 0.3 });
    io.observe(el);
    return () => { dead = true; io.disconnect(); timers.forEach(clearTimeout); };
  }, []);

  const on = (k) => (lit >= k ? ' on' : '');

  return (
    <div className="mkFlow" ref={ref}>
      <div className={`fNode mic${on(0)}`}>
        <span className="t">Mic + call audio</span>
      </div>
      <span className={`fArrow${on(0)}`} aria-hidden="true"><i /></span>

      <div className={`fBox${on(1)}`}>
        <span className="cap">Your laptop</span>
        <div className="stages">
          {STEPS.map((s, k) => (
            <span key={s} className={`st${lit >= 1 ? ' on' : ''}`} style={{ '--k': k }}>{s}</span>
          ))}
        </div>

        {/* the only thing that leaves, and what it carries */}
        <div className={`fUp${on(3)}`}>
          <span className="line" aria-hidden="true" />
          <span className="srv">Server</span>
          <span className="carries">minutes · language pair</span>
        </div>
      </div>

      <span className={`fArrow${on(2)}`} aria-hidden="true"><i /></span>
      <div className={`fNode${on(2)}`}><span className="t">Virtual cable</span></div>
      <span className={`fArrow${on(3)}`} aria-hidden="true"><i /></span>
      <div className={`fNode${on(3)}`}><span className="t">Call</span></div>

      <p className="fNever">
        <span className="x">audio</span>
        <span className="x">text of what was said</span>
        <b>never sent</b>
      </p>
    </div>
  );
}
