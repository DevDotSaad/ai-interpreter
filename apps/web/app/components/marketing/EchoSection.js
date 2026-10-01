'use client';

import Echo from './Echo';
import { askEcho, SUGGESTIONS } from './AskEcho';

/**
 * The introduction to Echo, and the only job of this section.
 *
 * It used to type five feature lines at you with a row of chips beside them.
 * The chips were buttons that scrolled the page somewhere; the lines were
 * marketing copy delivered one character at a time. Neither answered a
 * question. Echo now does, so the section's job is to say that and get out of
 * the way.
 */
export default function EchoSection() {
  return (
    <section className="mkSection mkJarvis" id="ask">
      <div className="mkWrap">
        <div className="mkJarvisGrid">
          <div className="mkOrb"><Echo state="listening" size={168} /></div>

          <div className="mkSays">
            <h2 className="mkTitle mkReveal" style={{ marginBottom: 10 }}>
              Ask me anything about the product.
            </h2>
            <p className="mkLead mkReveal" style={{ marginBottom: 20 }}>
              I answer from this site and nothing else. If the answer is not here
              yet, I will say so rather than make one up.
            </p>
            <div className="mkChips mkReveal">
              {SUGGESTIONS.map((s) => (
                <button key={s} type="button" className="mkChipBtn"
                        onClick={() => askEcho(s)}>
                  {s}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
