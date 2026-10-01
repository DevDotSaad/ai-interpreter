import Doc from '../components/marketing/Doc';
import { STEPS, NOT_DOES } from '../../lib/content';

export const metadata = { title: 'How it works — AI Interpreter' };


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
        {NOT_DOES.map((t) => <li key={t}>{t}</li>)}
      </ul>
    </Doc>
  );
}
