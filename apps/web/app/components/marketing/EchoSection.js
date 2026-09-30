'use client';

import { useEffect, useRef, useState } from 'react';
import { Cpu, EyeOff, MessagesSquare, Radio, Volume2 } from 'lucide-react';
import { reduced } from './Chrome';
import Echo from './Echo';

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

export default function EchoSection() {
  const [i, setI] = useState(0);
  const [typed, setTyped] = useState('');
  const [paused, setPaused] = useState(false);
  const typing = typed.length < LINES[i].say.length;
  const state = reduced() ? 'idle' : (typing ? 'listening' : 'speaking');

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
      {/* The rail gutter, like every section after the hero: Echo sits at the
          page's left edge otherwise, and the fixed timecodes draw through it. */}
      <div className="mkWrap mkWithRail">
        <div />
        <div className="mkJarvisGrid">
          <div className="mkOrb"><Echo state={state} size={180} /></div>

          <div className="mkSays">
            <p className="mkBubble" aria-live="polite">
              {typed}
              {!reduced() && typed.length < LINES[i].say.length
                ? <span className="mkCaret" /> : null}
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
      </div>
    </section>
  );
}
