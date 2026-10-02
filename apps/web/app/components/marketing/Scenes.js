'use client';

import Image from 'next/image';
import { useEffect, useRef, useState } from 'react';
import { Check, Download, Mic, MicOff, Volume2 } from 'lucide-react';
import { reduced } from './Chrome';

/* ------------------------------------------------------- 00:00  Install
   A laptop on a desk, drawn rather than photographed: this is a diagram of an
   installer, and a stock photo of a laptop would add nothing but weight. */
export function InstallScene() {
  const [done, setDone] = useState(false);

  useEffect(() => {
    if (reduced()) { setDone(true); return; }
    let t2;
    const t1 = setTimeout(() => setDone(true), 2600);
    const loop = setInterval(() => {
      setDone(false);
      t2 = setTimeout(() => setDone(true), 1400);
    }, 6200);
    return () => { clearTimeout(t1); clearTimeout(t2); clearInterval(loop); };
  }, []);

  return (
    <div className="mkDesk">
      <div className="mkDeskLid">
        <div className="mkInstaller">
          <div className="row">
            <span className="ico"><Download size={16} /></span>
            <div>
              <b>AI-Interpreter-Setup.exe</b>
              <span>Windows 10 and 11 · about 1.4 GB with the models</span>
            </div>
          </div>
          <div className="bar"><i className={done ? 'full' : ''} /></div>
          <div className={`state${done ? ' ok' : ''}`}>
            {done ? <><Check size={14} /> Installed — the virtual microphone is ready</>
                  : 'Installing…'}
          </div>
        </div>
      </div>
      <div className="mkDeskBase"><span /></div>
      <div className="mkDeskShadow" aria-hidden="true" />
    </div>
  );
}

/* --------------------------------------------------- 00:14  They speak
   Two tiles: them, and you as initials. Theirs speaks; a caption lands on
   your side. */
export function TheySpeakScene() {
  const [on, setOn] = useState(false);
  useEffect(() => {
    if (reduced()) { setOn(true); return; }
    const t = setInterval(() => setOn((v) => !v), 3200);
    return () => clearInterval(t);
  }, []);

  return (
    <div className="mkMini">
      <div className="mkMiniTiles">
        <div className={`mkTile${on ? ' talking' : ''}`}>
          <Image src="/people/they-speak.webp" alt="" width={480} height={360}
                 sizes="220px" loading="lazy" />
          <span className="nm"><Mic size={11} strokeWidth={2.4} />Claire</span>
        </div>
        {/* Your own tile, the way a call app shows it when your camera is off:
            a mic and a name, not a two-letter monogram. "YO" read as a typo. */}
        <div className="mkTile you">
          <span className="selfIcon" aria-hidden="true"><MicOff size={22} strokeWidth={1.7} /></span>
          <span className="nm"><Mic size={11} strokeWidth={2.4} />You</span>
        </div>
      </div>
      <div className="mkCards" style={{ marginTop: 12 }}>
        <div className="mkCard" style={{ opacity: on ? 1 : 0.25, transition: 'opacity .5s ease' }}>
          <div className="tr">The pricing works for us, but the timeline is tight.</div>
          <div className="or">Le prix nous convient, mais le calendrier est serré.</div>
        </div>
      </div>
    </div>
  );
}

/* --------------------------------------------------- 01:02  You answer
   Your waveform, a cable, and their tile receiving French. */
export function AnswerScene() {
  const ref = useRef(null);
  useEffect(() => {
    const root = ref.current;
    if (!root || reduced()) return;
    let killed = false, ctx;
    (async () => {
      const mod = await import('gsap');
      if (killed) return;
      const gsap = mod.gsap || mod.default;
      ctx = gsap.context(() => {
        gsap.utils.toArray('[data-ab]').forEach((b, i) => {
          gsap.to(b, {
            scaleY: 0.3 + ((i * 47) % 80) / 100, transformOrigin: '50% 50%',
            duration: 0.32 + (i % 4) * 0.07, repeat: -1, yoyo: true,
            ease: 'sine.inOut', delay: i * 0.05,
          });
        });
        // A pulse travelling the cable: the direction of travel is the point.
        gsap.fromTo('[data-pulse]', { attr: { offset: 0 } },
          { attr: { offset: 1 }, duration: 1.9, repeat: -1, ease: 'none' });
      }, root);
    })();
    return () => { killed = true; ctx?.revert(); };
  }, []);

  return (
    <div className="mkAnswer" ref={ref}>
      <div className="mkYou">
        <span className="cap">You</span>
        <div className="mkYouWave" aria-hidden="true">
          {Array.from({ length: 11 }).map((_, i) => (
            <i key={i} data-ab style={{ transformBox: 'fill-box' }} />
          ))}
        </div>
        <span className="sub">English in</span>
      </div>

      <svg className="mkCable" viewBox="0 0 220 60" aria-hidden="true">
        <defs>
          <linearGradient id="cablePulse" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0" stopColor="#22D3EE" stopOpacity="0" />
            <stop data-pulse offset="0" stopColor="#22D3EE" stopOpacity="1" />
            <stop offset="1" stopColor="#22D3EE" stopOpacity="0" />
          </linearGradient>
        </defs>
        <path d="M4 30 q55 -26 106 0 q55 26 106 0" fill="none"
              stroke="var(--mk-line)" strokeWidth="3" strokeLinecap="round" />
        <path d="M4 30 q55 -26 106 0 q55 26 106 0" fill="none"
              stroke="url(#cablePulse)" strokeWidth="3.5" strokeLinecap="round" />
      </svg>

      <div className="mkThem">
        <div className="mkTile talking">
          <Image src="/people/answer.webp" alt="" width={480} height={360}
                 sizes="200px" loading="lazy" />
          <span className="nm"><Volume2 size={11} strokeWidth={2.4} />Théo</span>
        </div>
        <div className="mkCard you" style={{ marginTop: 10 }}>
          <div className="tr">J&apos;enverrai le calendrier révisé cet après-midi.</div>
          <div className="or">I will send the revised schedule this afternoon.</div>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------- use cases strip */
const CASES = [
  { src: '/people/case-paris.webp', role: 'Sales call · Paris', pair: 'FR → EN',
    tr: 'The pricing works for us, but the timeline is tight.',
    or: 'Le prix nous convient, mais le calendrier est serré.' },
  { src: '/people/case-dubai.webp', role: 'Support · Dubai', pair: 'EN → AR',
    tr: 'هل يمكنك مشاركة رقم الطلب؟', or: 'Can you share the order number?' },
  { src: '/people/case-delhi.webp', role: 'Interview · Delhi', pair: 'HI → EN',
    tr: 'I have worked on migrations like this before.',
    or: 'मैंने पहले भी ऐसे माइग्रेशन पर काम किया है।' },
];

export function UseCases() {
  return (
    <div className="mkCases" data-stagger>
      {CASES.map((c) => (
        <figure className="mkCase" key={c.role} data-stagger-item>
          <div className="mkTile">
            <Image src={c.src} alt="" width={480} height={360}
                   sizes="(max-width: 720px) 90vw, 320px" loading="lazy" />
            <span className="pair">{c.pair}</span>
          </div>
          <figcaption>{c.role}</figcaption>
          <div className="mkCard">
            <div className="tr">{c.tr}</div>
            <div className="or">{c.or}</div>
          </div>
        </figure>
      ))}
    </div>
  );
}
