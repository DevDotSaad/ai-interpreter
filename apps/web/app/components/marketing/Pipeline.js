'use client';

import { useEffect, useRef, useState } from 'react';
import { AudioLines, Ear, FileText, Languages as Lang, PhoneCall, Volume2 } from 'lucide-react';
import { reduced } from './Chrome';
import Echo from './Echo';
import { askEcho } from './AskEcho';
import { CAPTION_PAIRS, PIPELINE, PIPELINE_NOTE } from '../../../lib/content';

/**
 * INSIDE ONE SENTENCE - the pipeline as a control-room schematic.
 *
 * A pulse walks the six stages while one sentence goes through them, then the
 * next sentence starts. It is a diagram of what the software does, so it shows
 * words and waveforms and no numbers at all: the moment a tile reads "1.3 s" it
 * stops being a schematic and starts being a measurement, and the only measured
 * figures on this site are the ones with the machine they were taken on printed
 * beside them.
 *
 * The loop is a chain of timeouts rather than state the whole tree re-renders
 * on; the only React state here is which node is lit and which sentence is in
 * flight, so a 9-second loop costs about a dozen renders.
 */
const ICONS = [AudioLines, Ear, FileText, Lang, Volume2, PhoneCall];
const STEP_MS = 1400;          // a node holds the pulse this long
const HAND_MS = 260;           // and the connector carries it for this
const PAIRS = CAPTION_PAIRS.slice(0, 4);

export default function Pipeline({ showEchoNarrator = true }) {
  const rootRef = useRef(null);
  const [armed, setArmed] = useState(false);     // assembled, loop may start
  const [active, setActive] = useState(-1);      // which node holds the pulse
  const [handing, setHanding] = useState(-1);    // which connector is carrying
  const [pair, setPair] = useState(0);
  const [hover, setHover] = useState(null);
  const [still, setStill] = useState(false);

  // ---- assemble on scroll -------------------------------------------------
  useEffect(() => {
    const el = rootRef.current;
    if (!el) return;
    if (reduced()) { setStill(true); setArmed(true); return; }
    const io = new IntersectionObserver(([e]) => {
      if (e.isIntersecting) { el.classList.add('in'); setArmed(true); io.unobserve(el); }
    }, { rootMargin: '0px 0px -15% 0px', threshold: 0.15 });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  // ---- the loop -----------------------------------------------------------
  useEffect(() => {
    if (!armed || still) return;
    let dead = false;
    const timers = [];
    const wait = (ms) => new Promise((r) => timers.push(setTimeout(r, ms)));

    (async () => {
      // Let the connectors finish drawing before the first pulse sets off.
      await wait(700);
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
        await wait(600);
      }
    })();

    return () => { dead = true; timers.forEach(clearTimeout); };
  }, [armed, still]);

  const [en, fr] = PAIRS[pair];
  const shown = hover != null ? hover : active;
  // Hovering holds the explanation; otherwise Echo narrates the live stage.
  const bubble = hover != null
    ? PIPELINE[hover].explain
    : (active >= 0 ? PIPELINE[active].narrate : PIPELINE[0].narrate);

  return (
    <section className="mkSection mkHudSection" id="inside" ref={rootRef}>
      <div className="mkWrap">
        <p className="mkEyebrow mkReveal">Inside one sentence</p>
        <h2 className="mkTitle mkReveal">What happens between them speaking and you hearing it.</h2>

        <div className={`mkHud${showEchoNarrator ? ' withEcho' : ''}${still ? ' still' : ''}`}>
          <div className="mkHudBadges">
            <span className="b on"><i /> ON DEVICE</span>
            <span className="b"><i className="dot" /> LISTENING</span>
          </div>

          <div className="mkHudBody">
            {showEchoNarrator ? (
              <div className="mkHudEcho">
                <Echo state={still ? 'idle' : (active >= 0 ? 'speaking' : 'listening')} size={96} />
                <p className="mkHudBubble" key={bubble} aria-live="polite">{bubble}</p>
              </div>
            ) : null}

            <div className="mkHudTracks">
              <ol className="mkHudTrack">
                {PIPELINE.map((node, i) => {
                  const Icon = ICONS[i];
                  const on = still || i === active || i === hover;
                  return (
                    <li key={node.key}
                        className={`mkNode${on ? ' on' : ''}${hover === i ? ' big' : ''}`}
                        style={{ '--i': i }}
                        onMouseEnter={() => setHover(i)}
                        onMouseLeave={() => setHover(null)}
                        onFocus={() => setHover(i)}
                        onBlur={() => setHover(null)}
                        tabIndex={0}>
                      <span className="ic"><Icon size={18} strokeWidth={1.6} /></span>
                      <span className="lbl">{node.label}</span>

                      <span className="read">
                        {i === 2 ? <b className="fr">{fr}</b>
                          : i === 3 ? <b className="en">{en}</b>
                          : node.readout}
                      </span>

                      {i === 0 || i === 4 ? (
                        <span className={`bars${on ? ' go' : ''}`} aria-hidden="true">
                          {[6, 11, 7, 13, 8, 10, 5].map((h, k) =>
                            <i key={k} style={{ '--h': `${h}px`, '--d': `${k * 70}ms` }} />)}
                        </span>
                      ) : null}
                      {i === 1 ? (
                        <span className={`vad${on ? ' go' : ''}`} aria-hidden="true">
                          {[0, 1, 2, 3, 4].map((k) =>
                            <i key={k} style={{ '--d': `${k * 90}ms` }} />)}
                        </span>
                      ) : null}
                      {i === 5 ? (
                        <span className={`tile${on ? ' go' : ''}`} aria-hidden="true">
                          <b /><b /><b />
                        </span>
                      ) : null}

                      {i < PIPELINE.length - 1 ? (
                        <span className={`wire${handing === i ? ' fire' : ''}`} aria-hidden="true">
                          <i />
                        </span>
                      ) : null}

                      {hover === i ? <span className="tip">{node.explain}</span> : null}
                    </li>
                  );
                })}
              </ol>

              {/* The other direction, dimmer and unnarrated: the same six
                  stages run for what you say, at the same time. */}
              <ol className="mkHudTrack back" aria-label="The same stages, the other way">
                {PIPELINE.map((node, i) => (
                  <li key={node.key} className={`mkNode${still || active >= 0 ? ' on' : ''}`}
                      style={{ '--i': PIPELINE.length - 1 - i }} aria-hidden="true">
                    <span className="lbl">{[...PIPELINE].reverse()[i].label}</span>
                    {i < PIPELINE.length - 1 ? (
                      <span className={`wire${handing === PIPELINE.length - 2 - i ? ' fire' : ''}`}>
                        <i />
                      </span>
                    ) : null}
                  </li>
                ))}
              </ol>
              <p className="mkHudWay"><span>They → you</span><span>You → them</span></p>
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
