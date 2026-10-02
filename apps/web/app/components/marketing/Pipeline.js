'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { AudioLines, Ear, FileText, Languages as Lang, PhoneCall, Volume2, VolumeX } from 'lucide-react';
import { reduced } from './Chrome';
import Echo from './Echo';
import { askEcho } from './AskEcho';
import { speak, cancelSpeech, useVoice } from './voice';
import { CAPTION_PAIRS, PIPELINE, PIPELINE_NOTE } from '../../../lib/content';

/**
 * INSIDE ONE SENTENCE - the pipeline as a control-room display.
 *
 * A pulse walks six stages while one sentence goes through them. The track sits
 * on a plane tilted away from the reader and flattens as the section arrives,
 * so it reads as a surface being brought level rather than a row of boxes.
 *
 * Deliberately no numbers anywhere in it. A tile reading "1.3 s" stops being a
 * schematic and becomes a measurement, and the only measured figures on this
 * site are the ones with the machine they were taken on printed beside them.
 *
 * One SVG filter in the whole thing, for the pulse trail. The sparks are CSS
 * box-shadows: a second blur filter over a scrolling band is not worth the
 * frames.
 */
const ICONS = [AudioLines, Ear, FileText, Lang, Volume2, PhoneCall];
const STEP_MS = 1700;
const HAND_MS = 320;
const PAIRS = CAPTION_PAIRS.slice(0, 4);
const MORPH_NODE = 3;               // Translate: the one the eye should land on

/**
 * Letters, so they can be flipped one at a time rather than faded as a block.
 *
 * Grouped by word: every letter is its own inline-block, and without the
 * grouping a line break can land inside a word - "revised s / chedule".
 */
function Letters({ text, cls }) {
  let n = -1;
  return (
    <span className={cls} aria-label={text}>
      {text.split(' ').map((word, w) => (
        <span className="w" key={`${w}-${word}`}>
          {Array.from(word).map((ch, k) => {
            n += 1;
            return (
              <i key={`${k}-${ch}`} style={{ '--k': Math.min(n, 46) }} aria-hidden="true">{ch}</i>
            );
          })}
          {w < text.split(' ').length - 1 ? <i className="sp" aria-hidden="true"> </i> : null}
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

    /* The tilt follows the section's own position. A rect read per scroll frame
       while it is near the viewport costs nothing, and unlike a cached trigger
       range it cannot end up measuring the wrong part of the page. */
    let wasFlat = null;
    const onScroll = () => {
      const plane = planeRef.current;
      if (!plane) return;
      const tracks = plane.firstElementChild;
      const r = el.getBoundingClientRect();
      const from = window.innerHeight * 0.95;
      const to = window.innerHeight * 0.35;
      const p = Math.max(0, Math.min(1, (from - r.top) / (from - to)));
      // Once it is level the transform comes off entirely rather than sitting
      // at rotateX(0deg), which would hold the 3D rendering context - and the
      // cost of re-rastering twelve tiles - open for the rest of the page.
      const flat = p >= 1;
      if (flat !== wasFlat) {
        wasFlat = flat;
        tracks?.classList.toggle('flat', flat);
      }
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
      await wait(800);                       // let the connectors finish drawing
      for (let n = 0; !dead; n = (n + 1) % PAIRS.length) {
        setPair(n);
        for (let i = 0; i < PIPELINE.length && !dead; i++) {
          setActive(i);
          setHanding(-1);
          await wait(STEP_MS);
          if (dead) return;
          if (i < PIPELINE.length - 1) {
            setHanding(i);
            await wait(HAND_MS);
          }
        }
        if (dead) return;
        setActive(-1);
        setHanding(-1);
        await wait(700);
      }
    })();
    return () => { dead = true; timers.forEach(clearTimeout); };
  }, [armed, still]);

  // ---- Echo says the stage out loud, when asked to ------------------------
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
  const bubble = hover != null
    ? PIPELINE[hover].explain
    : (active >= 0 ? PIPELINE[active].narrate : PIPELINE[0].narrate);
  const echoState = still ? 'idle'
    : speaking ? 'speaking'
    : (active >= 0 ? 'speaking' : 'listening');

  return (
    <section className="mkSection mkHudSection" id="inside" ref={rootRef}>
      {/* full-bleed band, faint grid, the diagram in the page's own column */}
      <div className="mkHudGrid" aria-hidden="true" />

      {/* One gradient and one filter for the whole section. They used to be
          declared inside every connector, which is five identical blur filters
          over a scrolling band for no benefit. */}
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

        <div className={`mkHud${showEchoNarrator ? ' withEcho' : ''}${still ? ' still' : ''}`}>
          <div className="mkHudBadges">
            <span className="b on"><i /> ON DEVICE</span>
            <span className="b"><i className="dot" /> LISTENING</span>

            {voiceAvailable ? (
              <button type="button" className={`vbtn${voiceOn ? ' on' : ''}`}
                      onClick={() => { if (voiceOn) cancelSpeech(); toggleVoice(); }}
                      aria-pressed={voiceOn}>
                {voiceOn ? <VolumeX size={13} /> : <Volume2 size={13} />}
                {voiceOn ? 'Mute Echo' : 'Hear Echo'}
              </button>
            ) : null}
          </div>

          <div className="mkHudBody">
            {showEchoNarrator ? (
              <div className="mkHudEcho">
                <Echo state={echoState} size={112} />
                <p className="mkHudBubble" key={bubble} aria-live="polite">{bubble}</p>
              </div>
            ) : null}

            <div className="mkHudPlane" ref={planeRef}>
              <div className="mkHudTracks">
                <ol className="mkHudTrack">
                  {PIPELINE.map((node, i) => {
                    const Icon = ICONS[i];
                    const on = still || i === active || i === hover;
                    return (
                      <li key={node.key}
                          className={`mkNode${on ? ' on' : ''}${hover === i ? ' big' : ''}`
                            + (i === MORPH_NODE ? ' wide' : '')}
                          style={{ '--i': i }}
                          onMouseEnter={() => onHover(i)}
                          onMouseLeave={() => onHover(null)}
                          onFocus={() => onHover(i)}
                          onBlur={() => onHover(null)}
                          tabIndex={0}>
                        <span className="edge" aria-hidden="true" />
                        <span className="ic"><Icon size={22} strokeWidth={1.6} /></span>
                        <span className="lbl">{node.label}</span>

                        <span className="read">
                          {i === 2 ? <b className="fr">{fr}</b>
                            : i === MORPH_NODE ? (
                              <span className={`morph${on ? ' go' : ''}`} key={`${pair}-${on}`}>
                                <Letters text={fr} cls="out" />
                                <Letters text={en} cls="in" />
                              </span>
                            )
                            : node.readout}
                        </span>

                        {i === 0 || i === 4 ? (
                          <span className={`bars${on ? ' go' : ''}`} aria-hidden="true">
                            {[8, 15, 9, 18, 11, 14, 7, 12].map((h, k) =>
                              <i key={k} style={{ '--h': `${h}px`, '--d': `${k * 70}ms` }} />)}
                          </span>
                        ) : null}
                        {i === 1 ? (
                          <span className={`vad${on ? ' go' : ''}`} aria-hidden="true">
                            {[0, 1, 2, 3, 4, 5].map((k) =>
                              <i key={k} style={{ '--d': `${k * 90}ms` }} />)}
                          </span>
                        ) : null}
                        {i === 5 ? (
                          <span className={`tile${on ? ' go' : ''}`} aria-hidden="true">
                            <b /><b /><b /><b />
                          </span>
                        ) : null}

                        {/* sparks, when the pulse lands */}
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

                        {hover === i ? <span className="tip">{node.explain}</span> : null}
                      </li>
                    );
                  })}
                </ol>

                {/* the other direction, same geometry, quieter */}
                <ol className="mkHudTrack back" aria-label="The same stages, the other way">
                  {[...PIPELINE].reverse().map((node, i) => (
                    <li key={node.key} className={`mkNode${still || active >= 0 ? ' on' : ''}`}
                        style={{ '--i': i }} aria-hidden="true">
                      <span className="lbl">{node.label}</span>
                      {i < PIPELINE.length - 1 ? (
                        <span className={`wire${handing === PIPELINE.length - 2 - i ? ' fire' : ''}`}>
                          <i className="head" />
                        </span>
                      ) : null}
                    </li>
                  ))}
                </ol>
                <p className="mkHudWay"><span>They → you</span><span>You → them</span></p>
              </div>
            </div>
          </div>

          <span className="mkScan" aria-hidden="true" />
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
