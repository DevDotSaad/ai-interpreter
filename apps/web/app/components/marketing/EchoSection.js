'use client';

import { useEffect, useRef, useState } from 'react';
import { Cpu, EyeOff, MessagesSquare, Radio, Volume2 } from 'lucide-react';
import { reduced } from './Chrome';
import Echo from './Echo';

/* It narrates what it does, in the first person, and every line is something
   the product actually does. No results, no numbers, no claims about outcomes -
   an assistant that oversells itself is the oldest tell in this category. */
const LINES = [
  { say: 'I listen to both sides of the call.', chip: 'Both directions', Icon: MessagesSquare },
  { say: 'I show you what they said, in your language.', chip: 'Live captions', Icon: Radio },
  { say: 'I say what you said, in theirs.', chip: 'Voice out', Icon: Volume2 },
  { say: 'Nobody on the call sees me.', chip: 'Invisible in screen-share', Icon: EyeOff },
  { say: 'Nothing leaves this machine.', chip: 'On device', Icon: Cpu },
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
            {/* Labels for the line being said, not controls. They used to be
                buttons that scrolled the page to a different section, which no
                one could connect to the chip they had just pressed. They now
                only light up in time with the typing. */}
            <ul className="mkChips">
              {LINES.map((l, n) => {
                const Icon = l.Icon;
                return (
                  <li key={l.chip} className={`mkChip${n === i ? ' on' : ''}`}
                      aria-current={n === i ? 'true' : undefined}>
                    <Icon size={16} strokeWidth={1.8} />
                    {l.chip}
                  </li>
                );
              })}
            </ul>
          </div>
        </div>
      </div>
    </section>
  );
}
