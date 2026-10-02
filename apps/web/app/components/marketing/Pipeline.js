'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { AudioLines, Ear, FileText, Languages as Lang, PhoneCall, Volume2, VolumeX } from 'lucide-react';
import { reduced } from './Chrome';
import Echo from './Echo';
import { askEcho } from './AskEcho';
import { speak, cancelSpeech, useVoice } from './voice';
import { CAPTION_PAIRS, PIPELINE, PIPELINE_NOTE } from '../../../lib/content';

/**
 * INSIDE ONE SENTENCE - six stages, one sentence, one row.
 *
 * Rebuilt to a fixed grid after the first version drifted: tiles were different
 * widths because one of them held a whole sentence, the sentence wrapped to a
 * word a line, and there were two bubbles saying different things at once.
 *
 * The rules now are simple enough to check by eye. Every tile is the same 160px
 * square and carries at most two words. The sentence lives on its own line
 * under the row, where it has the width to be read, and that is where the
 * French turns into the English. Echo says one thing at a time, in one bubble.
 *
 * Deliberately no numbers anywhere in it: a tile reading "1.3 s" stops being a
 * schematic and becomes a measurement, and the only measured figures on this
 * site are the ones with the machine they were taken on printed beside them.
 */
const ICONS = [AudioLines, Ear, FileText, Lang, PhoneCall, Volume2];
const TILE_ICONS = [AudioLines, Ear, FileText, Lang, Volume2, PhoneCall];
const STEP_MS = 1500;
const HAND_MS = 300;
const PAIRS = CAPTION_PAIRS.slice(0, 4);
const MORPH_AT = 3;                 // the sentence changes language at Translate

/** Letters, grouped by word so a line break can never land inside one. */
function Letters({ text, cls }) {
  let n = -1;
  const words = text.split(' ');
  return (
    <span className={cls} aria-label={text}>
      {words.map((word, w) => (
        <span className="w" key={`${w}-${word}`}>
          {Array.from(word).map((ch, k) => {
            n += 1;
            return <i key={`${k}-${ch}`} style={{ '--k': Math.min(n, 44) }} aria-hidden="true">{ch}</i>;
          })}
          {w < words.length - 1 ? <i className="sp" aria-hidden="true"> </i> : null}
        </span>
      ))}
    </span>
  );
}

export default function Pipeline({ showEchoNarrator = true }) {
  const rootRef = useRef(null);
  const planeRef = useRef(null);
  const [armed, setArmed] = useState(false);
  const [active, setActive] = useState(-1);
  const [handing, setHanding] = useState(-1);
  const [pair, setPair] = useState(0);
  const [hover, setHover] = useState(null);
  const [still, setStill] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [outgoing, setOutgoing] = useState(false);     // THEY → YOU by default
  const [voiceOn, toggleVoice, voiceAvailable] = useVoice();

  // ---- assemble, and bring the plane level ------------------------------
  useEffect(() => {
    const el = rootRef.current;
    if (!el) return;
    if (reduced()) { setStill(true); setArmed(true); return; }

    const io = new IntersectionObserver(([e]) => {
      if (e.isIntersecting) { el.classList.add('in'); setArmed(true); io.unobserve(el); }
    }, { rootMargin: '0px 0px -12% 0px', threshold: 0.12 });
    io.observe(el);

    let wasFlat = null;
    const onScroll = () => {
      const plane = planeRef.current;
      if (!plane) return;
      const tracks = plane.firstElementChild;
      const r = el.getBoundingClientRect();
      const from = window.innerHeight * 0.95;
      const to = window.innerHeight * 0.35;
      const p = Math.max(0, Math.min(1, (from - r.top) / (from - to)));
      /* Once level the transform comes off entirely rather than sitting at
         rotateX(0deg), which would hold a 3D rendering context - and the cost
         of re-rastering every tile - open for the rest of the page. */
      const flat = p >= 1;
      if (flat !== wasFlat) { wasFlat = flat; tracks?.classList.toggle('flat', flat); }
      if (!flat) plane.style.setProperty('--tilt', `${(1 - p) * 18}deg`);
    };
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll);
    return () => {
      io.disconnect();
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('resize', onScroll);
    };
  }, []);

  // ---- the loop ---------------------------------------------------------
  useEffect(() => {
    if (!armed || still) return;
    let dead = false;
    const timers = [];
    const wait = (ms) => new Promise((r) => timers.push(setTimeout(r, ms)));

    (async () => {
      await wait(700);
      for (let n = 0; !dead; n = (n + 1) % PAIRS.length) {
        setPair(n);
        for (let i = 0; i < PIPELINE.length && !dead; i++) {
          setActive(i);
          setHanding(-1);
          await wait(STEP_MS);
          if (dead) return;
          if (i < PIPELINE.length - 1) { setHanding(i); await wait(HAND_MS); }
        }
        if (dead) return;
        setActive(-1);
        setHanding(-1);
        await wait(600);
      }
    })();
    return () => { dead = true; timers.forEach(clearTimeout); };
  }, [armed, still]);

  // ---- Echo says the stage out loud, when asked to -----------------------
  useEffect(() => {
    if (!voiceOn || active < 0 || hover != null || still) return;
    speak(PIPELINE[active].narrate, {
      onStart: () => setSpeaking(true),
      onEnd: () => setSpeaking(false),
    });
  }, [active, voiceOn, hover, still]);

  useEffect(() => () => cancelSpeech(), []);

  const onHover = useCallback((i) => {
    setHover(i);
    if (i != null && voiceOn) {
      speak(PIPELINE[i].explain, {
        onStart: () => setSpeaking(true),
        onEnd: () => setSpeaking(false),
      });
    }
  }, [voiceOn]);

  const [en, fr] = PAIRS[pair];
  const source = outgoing ? en : fr;
  const result = outgoing ? fr : en;
  const sourceLang = outgoing ? 'English' : 'French';
  const resultLang = outgoing ? 'French' : 'English';
  const translated = active >= MORPH_AT || still;

  // One bubble: the hovered node's explanation, or the live stage's narration.
  const bubble = hover != null
    ? PIPELINE[hover].explain
    : (active >= 0 ? PIPELINE[active].narrate : PIPELINE[0].narrate);
  const echoState = still ? 'idle'
    : speaking ? 'speaking'
    : (active >= 0 ? 'speaking' : 'listening');

  return (
    <section className="mkSection mkHudSection" id="inside" ref={rootRef}>
      <div className="mkHudGrid" aria-hidden="true" />

      {/* One gradient and one filter for the whole section. */}
      <svg className="mkHudDefs" aria-hidden="true" focusable="false">
        <defs>
          <linearGradient id="mkTrailG" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#22D3EE" stopOpacity="0" />
            <stop offset="100%" stopColor="#67E8F9" stopOpacity="1" />
          </linearGradient>
          <filter id="mkTrailB" x="-30%" y="-200%" width="160%" height="500%">
            <feGaussianBlur stdDeviation="1.4" />
          </filter>
        </defs>
      </svg>

      <div className="mkWrap">
        <p className="mkEyebrow mkReveal">Inside one sentence</p>
        <h2 className="mkTitle mkReveal">What happens between them speaking and you hearing it.</h2>

        <div className={`mkHud${still ? ' still' : ''}`}>
          <span className="mkScan" aria-hidden="true" />

          <div className="mkHudBar">
            <span className="chip on"><i /> ON DEVICE</span>
            <span className="chip"><i className="dot" /> LISTENING</span>

            {/* which way the sentence is going */}
            <div className="mkWay" role="group" aria-label="Direction">
              <button type="button" className={outgoing ? '' : 'on'}
                      aria-pressed={!outgoing} onClick={() => setOutgoing(false)}>
                They → you
              </button>
              <button type="button" className={outgoing ? 'on' : ''}
                      aria-pressed={outgoing} onClick={() => setOutgoing(true)}>
                You → them
              </button>
            </div>

            {voiceAvailable ? (
              <button type="button" className={`vbtn${voiceOn ? ' on' : ''}`}
                      onClick={() => { if (voiceOn) cancelSpeech(); toggleVoice(); }}
                      aria-pressed={voiceOn}>
                {voiceOn ? <VolumeX size={13} /> : <Volume2 size={13} />}
                {voiceOn ? 'Mute Echo' : 'Hear Echo'}
              </button>
            ) : null}
          </div>

          {showEchoNarrator ? (
            <div className="mkHudEcho">
              <Echo state={echoState} size={72} />
              <p className="mkHudBubble" key={bubble} aria-live="polite">{bubble}</p>
            </div>
          ) : null}

          <div className={`mkHudPlane${outgoing ? ' rev' : ''}`} ref={planeRef}>
            <ol className="mkHudRow">
              {PIPELINE.map((node, i) => {
                const Icon = TILE_ICONS[i];
                const on = still || i === active || i === hover;
                return (
                  <li key={node.key}
                      className={`mkWfTile${on ? ' on' : ''}`}
                      style={{ '--i': i }}
                      onMouseEnter={() => onHover(i)}
                      onMouseLeave={() => onHover(null)}
                      onFocus={() => onHover(i)}
                      onBlur={() => onHover(null)}
                      tabIndex={0}
                      aria-label={`${node.label}: ${node.explain}`}>
                    <span className="edge" aria-hidden="true" />
                    <span className="ic"><Icon size={22} strokeWidth={1.6} /></span>
                    <span className="lbl">{node.label}</span>
                    <span className="read">{node.readout}</span>
                    <span className={`sparks${on ? ' go' : ''}`} aria-hidden="true">
                      {[0, 1, 2, 3, 4].map((k) => <i key={k} style={{ '--s': k }} />)}
                    </span>
                    {i < PIPELINE.length - 1 ? (
                      <span className={`wire${handing === i ? ' fire' : ''}`} aria-hidden="true">
                        <span className="trail">
                          <svg viewBox="0 0 40 8" preserveAspectRatio="none">
                            <line x1="0" y1="4" x2="40" y2="4" stroke="url(#mkTrailG)"
                                  strokeWidth="2.5" strokeLinecap="round" filter="url(#mkTrailB)" />
                          </svg>
                        </span>
                        <i className="head" />
                      </span>
                    ) : null}
                  </li>
                );
              })}
            </ol>
          </div>

          {/* the sentence, where there is room to read it */}
          <div className={`mkLine${translated ? ' done' : ''}`} key={`${pair}-${outgoing}`}>
            <div className="side">
              <span className="who">{sourceLang}</span>
              <p className="txt src">{source}</p>
            </div>
            <span className="mid" aria-hidden="true" />
            <div className="side out">
              <span className="who">{resultLang}</span>
              <p className="txt">
                <span className="morph">
                  <Letters text={source} cls="from" />
                  <Letters text={result} cls="to" />
                </span>
              </p>
            </div>
          </div>
        </div>

        <p className="mkHudNote">{PIPELINE_NOTE}</p>
        <button type="button" className="mkChipBtn mkHudAsk"
                onClick={() => askEcho('What happens to my voice during a call?')}>
          Ask Echo about this
        </button>
      </div>
    </section>
  );
}
