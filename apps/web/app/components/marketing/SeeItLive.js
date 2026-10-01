'use client';

import { useState } from 'react';
import { Play } from 'lucide-react';
import CallWindow from './CallWindow';

/**
 * PLACEHOLDER FOR THE REAL DEMO RECORDING.
 *
 * ===========================================================================
 * SWAP BEFORE LAUNCH. This frame must be replaced with a screen recording of
 * an actual call - same 16:9 box, a <video> with poster, muted, playsInline.
 * Until that exists, pressing play runs the same live loop the hero runs, at
 * full width. It is the product's own UI doing the thing it does.
 *
 * What it deliberately does NOT do is pretend to be a video: there is no fake
 * scrubber, no running timecode counting real seconds, no "recording" dot. A
 * mocked-up player that cannot be played is worse than an honest placeholder.
 * ===========================================================================
 */
export default function SeeItLive() {
  const [playing, setPlaying] = useState(false);

  return (
    /* Its own section inside the content column. It used to render bare, which
       put the frame at the page's full width where the fixed timecode rail
       drew across it and clipped its left edge. */
    <section className="mkSection tight mkDemoSection">
      <div className="mkWrap">
        <div className="mkDemo">
          <div className="mkDemoFrame">
            {playing ? (
              <div className="mkDemoRun"><CallWindow /></div>
            ) : (
              <button type="button" className="mkDemoPoster" onClick={() => setPlaying(true)}>
                <span className="play"><Play size={26} strokeWidth={2} fill="currentColor" /></span>
                <span className="label">See it live</span>
                <span className="sub">Runs the interpreter over a call, right here</span>
              </button>
            )}
          </div>
          <p className="mkDemoNote">
            This runs the product&rsquo;s own interface. A screen recording of a
            real call replaces it before launch.
          </p>
        </div>
      </div>
    </section>
  );
}
