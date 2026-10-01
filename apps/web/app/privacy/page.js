import Doc from '../components/marketing/Doc';
import { PRIVACY } from '../../lib/content';

export const metadata = { title: 'Privacy — AI Interpreter' };

const H = { fontFamily: 'var(--font-poppins)', fontSize: 19 };
const UL = { color: 'var(--mk-muted)', lineHeight: 1.75 };

export default function Page() {
  return (
    <Doc title="Nothing leaves this machine." lead={PRIVACY.lead}>
      <h2 style={H}>Stored on your computer</h2>
      <ul style={UL}>{PRIVACY.stored.map((t) => <li key={t}>{t}</li>)}</ul>

      <h2 style={{ ...H, marginTop: 32 }}>Sent to our server</h2>
      <ul style={UL}>{PRIVACY.sent.map((t) => <li key={t}>{t}</li>)}</ul>

      <h2 style={{ ...H, marginTop: 32 }}>Never sent, anywhere</h2>
      <ul style={UL}>{PRIVACY.never.map((t) => <li key={t}>{t}</li>)}</ul>

      <p style={{ color: 'var(--mk-muted)', marginTop: 32, lineHeight: 1.7 }}>
        {PRIVACY.offline}
      </p>
    </Doc>
  );
}
