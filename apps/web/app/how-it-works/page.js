import Doc from '../components/marketing/Doc';

export const metadata = { title: 'How it works — AI Interpreter' };

const STEPS = [
  ['Install it', 'One installer for Windows. It sets up the virtual microphone your call app reads as an input, and downloads the speech, translation and voice models once. Nothing is fetched again after that.'],
  ['Pick the two languages', 'Whose language you are reading, and which one you want to be heard in. The overlay remembers the pair.'],
  ['Take the call', 'Zoom, Meet, Teams, or a phone on speaker. The app listens to the call audio on your machine — it does not join the meeting, and the other side sees no extra participant.'],
  ['Read the next line', 'What they say arrives as a caption in your language a couple of seconds after they say it, and it is read aloud to you if you want.'],
  ['Be heard', 'What you say is translated and spoken into the virtual microphone. In the call app you select that microphone instead of your own, and the far end simply hears you in their language.'],
];

export default function Page() {
  return (
    <Doc title="How it works"
         lead="Five steps, and the third one is the only part that happens during the call.">
      <ol style={{ display: 'grid', gap: 28, padding: 0, listStyle: 'none', counterReset: 'n' }}>
        {STEPS.map(([h, p], i) => (
          <li key={h} style={{ display: 'grid', gridTemplateColumns: '34px 1fr', gap: 16 }}>
            <span style={{ fontFamily: 'var(--font-poppins)', color: 'var(--mk-accent)', fontWeight: 600 }}>
              {String(i + 1).padStart(2, '0')}
            </span>
            <div>
              <h2 style={{ fontFamily: 'var(--font-poppins)', fontSize: 19, margin: '0 0 6px', fontWeight: 600 }}>{h}</h2>
              <p style={{ margin: 0, color: 'var(--mk-muted)', lineHeight: 1.65 }}>{p}</p>
            </div>
          </li>
        ))}
      </ol>
      <h2 style={{ fontFamily: 'var(--font-poppins)', fontSize: 19, marginTop: 44 }}>What it does not do</h2>
      <ul style={{ color: 'var(--mk-muted)', lineHeight: 1.75 }}>
        <li>It does not join your meeting as a bot or a participant.</li>
        <li>It does not record the call or keep a transcript unless you ask it to.</li>
        <li>It does not translate a language pair that has not been measured — see the languages page.</li>
      </ul>
    </Doc>
  );
}
