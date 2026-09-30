'use client';

import { useEffect, useRef, useState } from 'react';
import { Cpu, EyeOff, MessagesSquare, Radio, Volume2 } from 'lucide-react';
import { reduced } from './Chrome';

/* It narrates what it does, in the first person, and every line is something
   the product actually does. No results, no numbers, no claims about outcomes -
   an assistant that oversells itself is the oldest tell in this category. */
const LINES = [
  { say: 'I listen to both sides of the call.', chip: 'Both directions', Icon: MessagesSquare, to: 2 },
  { say: 'I show you what they said, in your language.', chip: 'Live captions', Icon: Radio, to: 1 },
  { say: 'I say what you said, in theirs.', chip: 'Voice out', Icon: Volume2, to: 2 },
  { say: 'Nobody on the call sees me.', chip: 'Invisible in screen-share', Icon: EyeOff, to: 0 },
  { say: 'Nothing leaves this machine.', chip: 'On device', Icon: Cpu, to: 3 },
];

const HOLD = 3500;
const TYPE_MS = 26;

export default function Jarvis() {
  const [i, setI] = useState(0);
  const [typed, setTyped] = useState('');
  const [paused, setPaused] = useState(false);
  const orbRef = useRef(null);
  const waveRef = useRef(null);

  // ---- the orb breathes, and the waveform moves while it is "speaking" ----
  useEffect(() => {
    const orb = orbRef.current;
    if (!orb || reduced()) return;
    let killed = false, ctx;
    (async () => {
      const mod = await import('gsap');
      if (killed) return;
      const gsap = mod.gsap || mod.default;
      ctx = gsap.context(() => {
        gsap.utils.toArray('[data-ring]').forEach((r, n) => {
          gsap.to(r, {
            scale: 1.06, opacity: 0.35, transformOrigin: '50% 50%',
            duration: 2.2 + n * 0.35, repeat: -1, yoyo: true, ease: 'sine.inOut',
            delay: n * 0.18,
          });
        });
      }, orb);
    })();
    return () => { killed = true; ctx?.revert(); };
  }, []);

  useEffect(() => {
    const wave = waveRef.current;
    if (!wave || reduced()) return;
    let killed = false, ctx;
    (async () => {
      const mod = await import('gsap');
      if (killed) return;
      const gsap = mod.gsap || mod.default;
      ctx = gsap.context(() => {
        gsap.utils.toArray('[data-bar]').forEach((b, n) => {
          gsap.to(b, {
            scaleY: 0.25 + ((n * 37) % 100) / 100,
            transformOrigin: '50% 50%',
            duration: 0.34 + (n % 4) * 0.08, repeat: -1, yoyo: true,
            ease: 'sine.inOut', delay: n * 0.05,
          });
        });
      }, wave);
    })();
    return () => { killed = true; ctx?.revert(); };
  }, []);

  // ---- type the line, hold, advance -------------------------------------
  useEffect(() => {
    let killed = false;
    const timers = [];
    const wait = (ms) => new Promise((r) => timers.push(setTimeout(r, ms)));
    const text = LINES[i].say;

    if (reduced()) { setTyped(text); return () => {}; }

    (async () => {
      setTyped('');
      for (let c = 1; c <= text.length && !killed; c++) {
        setTyped(text.slice(0, c));
        await wait(TYPE_MS);
      }
    })();
    return () => { killed = true; timers.forEach(clearTimeout); };
  }, [i]);

  useEffect(() => {
    if (paused) return;                        // hovering holds the current line
    const t = setTimeout(() => setI((n) => (n + 1) % LINES.length), HOLD);
    return () => clearTimeout(t);
  }, [i, paused]);

  const jump = (idx) => {
    const el = document.querySelectorAll('[data-moment]')[LINES[idx].to];
    if (el) el.scrollIntoView({ behavior: reduced() ? 'auto' : 'smooth', block: 'start' });
  };

  return (
    <section className="mkSection mkJarvis"
             onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)}>
      <div className="mkWrap mkJarvisGrid">
        <div className="mkOrb" ref={orbRef} aria-hidden="true">
          <svg viewBox="0 0 160 160" width="160" height="160">
            <defs>
              <radialGradient id="orbCore" cx="50%" cy="45%">
                <stop offset="0%" stopColor="#22D3EE" stopOpacity="0.55" />
                <stop offset="70%" stopColor="#22D3EE" stopOpacity="0.06" />
                <stop offset="100%" stopColor="#22D3EE" stopOpacity="0" />
              </radialGradient>
            </defs>
            <circle cx="80" cy="80" r="76" fill="url(#orbCore)" />
            {[70, 58, 46, 34].map((r, n) => (
              <circle key={r} data-ring cx="80" cy="80" r={r} fill="none"
                      stroke="#22D3EE" strokeWidth={n === 0 ? 1 : 1.25}
                      opacity={0.5 - n * 0.07} />
            ))}
            <circle cx="80" cy="80" r="16" fill="#22D3EE" opacity="0.22" />
            <g ref={waveRef} transform="translate(80 80)">
              {[-21, -14, -7, 0, 7, 14, 21].map((x, n) => (
                <rect key={x} data-bar x={x - 1.5} y={-11} width="3" height="22" rx="1.5"
                      fill="#0891B2" opacity={0.85} style={{ transformBox: 'fill-box' }} />
              ))}
            </g>
          </svg>
        </div>

        <div className="mkSays">
          <p className="mkBubble" aria-live="polite">
            {typed}
            {!reduced() && typed.length < LINES[i].say.length ? <span className="mkCaret" /> : null}
          </p>
          <div className="mkChips">
            {LINES.map((l, n) => {
              const Icon = l.Icon;
              return (
                <button key={l.chip} type="button"
                        className={`mkChip${n === i ? ' on' : ''}`}
                        aria-current={n === i}
                        onClick={() => { setI(n); jump(n); }}>
                  <Icon size={16} strokeWidth={1.8} />
                  {l.chip}
                </button>
              );
            })}
          </div>
        </div>
      </div>
    </section>
  );
}
