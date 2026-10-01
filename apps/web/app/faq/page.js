import Doc from '../components/marketing/Doc';
import { QA } from '../../lib/content';

export const metadata = { title: 'FAQ — AI Interpreter' };


export default function Page() {
  return (
    <Doc title="Questions" lead="The ones worth answering before you download anything.">
      <div style={{ display: 'grid', gap: 26 }}>
        {QA.map(([q, a]) => (
          <div key={q}>
            <h2 style={{ fontFamily: 'var(--font-poppins)', fontSize: 17.5, margin: '0 0 6px', fontWeight: 600 }}>{q}</h2>
            <p style={{ margin: 0, color: 'var(--mk-muted)', lineHeight: 1.7 }}>{a}</p>
          </div>
        ))}
      </div>
    </Doc>
  );
}
