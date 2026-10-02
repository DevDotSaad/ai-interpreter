'use client';

import { useEffect, useRef, useState } from 'react';
import { Check, ExternalLink } from 'lucide-react';
import { reduced } from './Chrome';

/* EXAMPLE VALUES. Nothing here is measured, reported or claimed - it is the
   shape of the line the app prints after a session, filled with a plausible
   session so the picture is legible. If these ever need to be real they have to
   come from a real session, not from here. */
const EXAMPLE = { minutes: 12, segments: 34 };

/**
 * The end of a call, in three stages, driven by scroll:
 *   1. the window, with Stop & save about to be pressed
 *   2. it collapses into the saved-summary line the overlay actually prints
 *   3. the summary slides into the dashboard
 *
 * Scrubbed rather than auto-playing: it is a sequence of consequences, and the
 * reader should be able to sit on any one of them.
 */
export default function EndOfCall() {
  const rootRef = useRef(null);
  const [stage, setStage] = useState(0);

  useEffect(() => {
    if (reduced()) { setStage(2); return; }     // show the outcome, not the trick

    /* Read the element's LIVE position every frame instead of asking a
     * ScrollTrigger where it thinks the element is.
     *
     * The scrub version could not be made to work here. Its cached start/end
     * came out ~2138px above the real section - the height of the pinned booth
     * section's spacer, which sits between them - and calling refresh() did not
     * correct it, so the trigger's range never overlapped any real scroll
     * position and the section was frozen on whichever stage it had last seen.
     *
     * A bounding rect has nothing to cache and no spacer to miss: it is where
     * the element is, now. The cost is one rect read per animation frame while
     * the section is near the viewport, which is nothing.
     */
    /* A scroll listener, not a rAF loop: a loop burns a frame callback forever
     * for a section that is off screen most of the time, and rAF is throttled
     * hard in some embedded browsers - which made the stage look frozen while
     * the maths underneath it was correct. */
    let last = -1;
    const update = () => {
      const el = rootRef.current;
      if (!el) return;
      const top = el.getBoundingClientRect().top;
      const from = window.innerHeight * 0.82;    // stage 0 begins
      const to = window.innerHeight * 0.18;      // stage 2 complete
      const p = Math.max(0, Math.min(1, (from - top) / (from - to)));
      const next = p < 0.34 ? 0 : p < 0.68 ? 1 : 2;
      if (next !== last) { last = next; setStage(next); }
    };
    update();
    window.addEventListener('scroll', update, { passive: true });
    window.addEventListener('resize', update);
    return () => {
      window.removeEventListener('scroll', update);
      window.removeEventListener('resize', update);
    };
  }, []);

  return (
    /* Two columns, because one of them used to be empty: the call collapsed into
       a saved line on the left and the dashboard appeared underneath it, which
       left the right half of a full-width section doing nothing at all. The
       three stages are unchanged - they now drive both sides at once. */
    <div className="mkEnd" ref={rootRef} data-stage={stage}>
     <div className="mkEndLeft">
      <div className={`mkEndCall${stage === 0 ? ' on' : ''}`}>
        <div className="mkCall">
          <div className="mkCallBar">
            <i /><i /><i />
            <span className="lbl">ZOOM · FR → EN</span>
            <span style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 8 }}>
              <span className="mkDot" />
              <span className="mkState">Listening</span>
              <span className="mkTime">12:04</span>
            </span>
          </div>
          <div className="mkCallBody" style={{ minHeight: 132, alignContent: 'end' }}>
            <div className="mkCards">
              <div className="mkCard">
                <div className="tr">Speak to you on Friday, and thanks for your patience.</div>
                <div className="or">Parlez-vous vendredi, et merci pour votre patience.</div>
              </div>
            </div>
            <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 12 }}>
              <span className={`mkPress${stage >= 1 ? ' down' : ''}`}>Stop &amp; save</span>
            </div>
          </div>
        </div>
      </div>

      {/* 2 --- the line the overlay prints when a session is written --------- */}
      <div className={`mkSaved${stage === 1 ? ' on' : ''}`}>
        <Check size={18} />
        <span>
          Saved · {EXAMPLE.minutes}m · {EXAMPLE.segments} segments ·{' '}
          <a href="/dashboard">view in dashboard</a>
        </span>
      </div>

     </div>

      {/* the hand-off between the two halves */}
      <span className={`mkEndArrow${stage >= 1 ? ' on' : ''}`} aria-hidden="true">
        <svg viewBox="0 0 90 40" width="90" height="40">
          <path d="M 4 20 C 30 20, 40 8, 62 8" fill="none" stroke="currentColor"
                strokeWidth="2" strokeLinecap="round" pathLength="100"
                className="p" />
          <path d="M 56 3 l 8 5 l -8 5" fill="none" stroke="currentColor"
                strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"
                className="h" />
        </svg>
      </span>

      {/* 3 --- and where it lands ------------------------------------------- */}
      <div className={`mkDash${stage === 2 ? ' on' : ''}`} aria-hidden={stage !== 2}>
        <div className="mkDashHead">
          <span className="mkDashDot" />
          <strong>Dashboard</strong>
        </div>
        <div className="mkDashBody">
          <div className="mkRing">
            <svg viewBox="0 0 84 84" width="84" height="84">
              <circle cx="42" cy="42" r="34" fill="none" stroke="var(--mk-line)" strokeWidth="9" />
              <circle cx="42" cy="42" r="34" fill="none" stroke="var(--mk-accent)" strokeWidth="9"
                      strokeLinecap="round" strokeDasharray="214"
                      strokeDashoffset={stage === 2 ? 214 - 214 * 0.4 : 214}
                      transform="rotate(-90 42 42)"
                      style={{ transition: 'stroke-dashoffset 1.1s cubic-bezier(.22,1,.36,1)' }} />
            </svg>
            <div className="mkRingLabel">
              <b>{EXAMPLE.minutes}</b>
              <span>of 30 min</span>
            </div>
          </div>
          <table className="mkDashTable">
            <thead><tr><th>Session</th><th>Languages</th><th className="num">Minutes</th></tr></thead>
            <tbody>
              <tr>
                <td>Today</td>
                <td>French → English</td>
                <td className="num">{EXAMPLE.minutes}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <a className="mkDashLink" href="/dashboard">
          Open the dashboard <ExternalLink size={14} />
        </a>
      </div>
    </div>
  );
}
