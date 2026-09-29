'use client';

import { forwardRef, useEffect, useRef, useState } from 'react';
import { reduced } from './Chrome';

/* The four lines the hero loops. Real French, and the English the product
   would put on screen - not invented marketing copy pretending to be output. */
export const LINES = [
  { fr: "Le client a dit que le déploiement doit être poussé sur AWS d'ici vendredi.",
    en: 'The client said the deployment must be pushed to AWS by Friday.' },
  { fr: 'Le prix nous convient, mais le calendrier est serré.',
    en: 'The pricing works for us, but the timeline is tight.' },
  { fr: "Pouvons-nous déplacer la date de livraison à la fin du mois ?",
    en: 'Could we move the delivery date to the end of the month?' },
  { fr: "J'enverrai le calendrier révisé cet après-midi.",
    en: 'I will send the revised schedule this afternoon.' },
];

const WAVE = [4, 9, 14, 7, 12, 5, 10, 6];

/**
 * The call window. One component, three jobs:
 *   - the hero's self-playing loop (mode "loop")
 *   - the flattened panel the how-it-works section morphs (mode "steps")
 *   - the two-lane booth (mode "booth")
 *
 * The caption cards are the overlay's own component (see marketing.css), so
 * what a visitor sees here is what the product draws.
 */
const CallWindow = forwardRef(function CallWindow(
  { mode = 'loop', tilt = true, step = 0 }, ref,
) {
  const hostRef = useRef(null);
  const [typed, setTyped] = useState('');
  const [cards, setCards] = useState([]);
  const [speaking, setSpeaking] = useState(false);

  // ---- mouse tilt, +/-6 degrees -----------------------------------------
  useEffect(() => {
    const el = hostRef.current;
    if (!el || !tilt || reduced()) return;
    let raf = 0;
    const onMove = (e) => {
      const b = el.getBoundingClientRect();
      const x = (e.clientX - (b.left + b.width / 2)) / (b.width / 2);
      const y = (e.clientY - (b.top + b.height / 2)) / (b.height / 2);
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        const rx = Math.max(-1, Math.min(1, -y)) * 6;
        const ry = Math.max(-1, Math.min(1, x)) * 6;
        el.style.transform = `rotateX(${rx}deg) rotateY(${ry}deg)`;
      });
    };
    const onLeave = () => { cancelAnimationFrame(raf); el.style.transform = ''; };
    window.addEventListener('pointermove', onMove, { passive: true });
    window.addEventListener('pointerleave', onLeave);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerleave', onLeave);
    };
  }, [tilt]);

  // ---- the loop ----------------------------------------------------------
  useEffect(() => {
    if (mode !== 'loop') return;
    let cancelled = false;
    const timers = [];
    const wait = (ms) => new Promise((r) => timers.push(setTimeout(r, ms)));

    // Reduced motion gets the finished state, not a frozen empty window.
    if (reduced()) {
      setTyped(LINES[0].fr);
      setCards([{ ...LINES[0], id: 0 }]);
      return;
    }

    (async () => {
      for (let i = 0; !cancelled; i = (i + 1) % LINES.length) {
        const line = LINES[i];
        setTyped('');
        setSpeaking(false);
        for (let c = 1; c <= line.fr.length && !cancelled; c += 2) {
          setTyped(line.fr.slice(0, c));
          await wait(18);
        }
        if (cancelled) return;
        await wait(380);
        setCards((prev) => [...prev, { ...line, id: `${i}-${Date.now()}` }].slice(-3));
        await wait(420);
        setSpeaking(true);
        await wait(1500);
        setSpeaking(false);
        await wait(900);
      }
    })();

    return () => { cancelled = true; timers.forEach(clearTimeout); };
  }, [mode]);

  const setRefs = (node) => {
    hostRef.current = node;
    if (typeof ref === 'function') ref(node);
    else if (ref) ref.current = node;
  };

  return (
    <div className="mkCall" ref={setRefs}>
      <div className="mkCallBar">
        <i /><i /><i />
        <span>{mode === 'booth' ? 'BOTH DIRECTIONS' : 'ZOOM · FR → EN'}</span>
        <span style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 8 }}>
          <span className="mkDot" />
          <span className="mkState">Listening</span>
          <span className="mkTime">04:12</span>
        </span>
      </div>

      {mode === 'booth' ? (
        <div className="mkCallBody mkBooth">
          <div>
            <div className="mkColhead">Them</div>
            <div className="mkCards">
              <div className="mkCard">
                <div className="tr">{LINES[0].en}</div>
                <div className="or">{LINES[0].fr}</div>
              </div>
              <div className="mkCard">
                <div className="tr">{LINES[2].en}</div>
                <div className="or">{LINES[2].fr}</div>
              </div>
            </div>
          </div>
          <div>
            <div className="mkColhead">You</div>
            <div className="mkCards">
              <div className="mkCard you">
                <div className="tr">Je vous envoie le calendrier révisé cet après-midi.</div>
                <div className="or">I will send you the revised schedule this afternoon.</div>
              </div>
            </div>
          </div>
        </div>
      ) : mode === 'steps' ? (
        <div className="mkCallBody">
          <StepInner step={step} />
        </div>
      ) : (
        <div className="mkCallBody">
          <div className="mkTyping">
            <b>{typed}</b><span className="mkCaret" />
          </div>
          <div className="mkCards">
            {cards.map((c) => (
              <div className="mkCard" key={c.id}>
                <div className="tr">{c.en}</div>
                <div className="or">{c.fr}</div>
              </div>
            ))}
          </div>
          <div style={{ display: 'flex', alignItems: 'center' }}>
            <div className={`mkWave${speaking ? ' on' : ''}`} aria-hidden="true">
              {WAVE.map((h, i) => (
                <i key={i} style={{ height: speaking ? h + 4 : 4 }} />
              ))}
            </div>
            {speaking ? <span className="mkSpoken">spoken</span> : null}
          </div>
        </div>
      )}
    </div>
  );
});

function StepInner({ step }) {
  if (step === 0) {
    return (
      <div style={{ display: 'grid', placeItems: 'center', minHeight: 268, gap: 10 }}>
        <div style={{ fontFamily: 'var(--font-poppins)', fontSize: 20, fontWeight: 600 }}>
          AI-Interpreter-Setup.exe
        </div>
        <div style={{ color: 'var(--mk-muted)', fontSize: 14 }}>
          One installer. No drivers to pick, no keys to paste.
        </div>
      </div>
    );
  }
  if (step === 1) {
    return (
      <div style={{ display: 'grid', placeItems: 'center', minHeight: 268, gap: 14 }}>
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', justifyContent: 'center' }}>
          {['Zoom', 'Meet', 'Teams', 'A phone on speaker'].map((s) => (
            <span key={s} className="mkTag">{s}</span>
          ))}
        </div>
        <div style={{ color: 'var(--mk-muted)', fontSize: 14, textAlign: 'center' }}>
          It listens to the call audio, not to the meeting.
        </div>
      </div>
    );
  }
  return (
    <div className="mkCards" style={{ minHeight: 268, justifyContent: 'center' }}>
      <div className="mkCard">
        <div className="tr">{LINES[0].en}</div>
        <div className="or">{LINES[0].fr}</div>
      </div>
      <div className="mkCard">
        <div className="tr">{LINES[1].en}</div>
        <div className="or">{LINES[1].fr}</div>
      </div>
    </div>
  );
}

export default CallWindow;
