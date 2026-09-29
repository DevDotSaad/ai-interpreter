'use client';

import { useEffect, useState } from 'react';
import { reduced } from './Chrome';

/* The four lines the hero loops. Real French, and the English the product would
   put on screen - not invented copy pretending to be output. */
export const LINES = [
  { fr: "Le client a dit que le déploiement doit être poussé sur AWS d'ici vendredi.",
    en: 'The client said the deployment must be pushed to AWS by Friday.' },
  { fr: 'Le prix nous convient, mais le calendrier est serré.',
    en: 'The pricing works for us, but the timeline is tight.' },
  { fr: 'Pouvons-nous déplacer la date de livraison à la fin du mois ?',
    en: 'Could we move the delivery date to the end of the month?' },
  { fr: "J'enverrai le calendrier révisé cet après-midi.",
    en: 'I will send the revised schedule this afternoon.' },
];

const WAVE = [4, 9, 14, 7, 12, 5, 10, 6];

/**
 * The call window: a French line types in, the English translation lands as a
 * caption card, the waveform pulses while it is spoken, then the next line.
 *
 * The caption cards are the product's own component (see marketing.css), mapped
 * to the light page. Under reduced motion it shows the finished state rather
 * than an empty frame.
 */
export default function CallWindow() {
  const [typed, setTyped] = useState('');
  const [cards, setCards] = useState([]);
  const [speaking, setSpeaking] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const timers = [];
    const wait = (ms) => new Promise((r) => timers.push(setTimeout(r, ms)));

    if (reduced()) {
      setTyped(LINES[1].fr);
      setCards([{ ...LINES[0], id: 'static' }]);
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
        setCards((prev) => [...prev, { ...line, id: `${i}-${Date.now()}` }].slice(-2));
        await wait(420);
        setSpeaking(true);
        await wait(1500);
        setSpeaking(false);
        await wait(900);
      }
    })();

    return () => { cancelled = true; timers.forEach(clearTimeout); };
  }, []);

  return (
    <div className="mkCall">
      <div className="mkCallBar">
        <i /><i /><i />
        <span className="lbl">ZOOM · FR → EN</span>
        <span style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 8 }}>
          <span className="mkDot" />
          <span className="mkState">Listening</span>
          <span className="mkTime">04:12</span>
        </span>
      </div>
      <div className="mkCallBody">
        <div className="mkTyping"><b>{typed}</b><span className="mkCaret" /></div>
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
            {WAVE.map((h, i) => <i key={i} style={{ height: speaking ? h + 4 : 4 }} />)}
          </div>
          {speaking ? <span className="mkSpoken">spoken</span> : null}
        </div>
      </div>
    </div>
  );
}
