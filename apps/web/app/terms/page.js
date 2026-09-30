import Doc from '../components/marketing/Doc';

export const metadata = { title: 'Terms — AI Interpreter' };

export default function Page() {
  return (
    <Doc title="Terms"
         lead="Not written yet. This page exists so the link in the footer goes somewhere honest rather than nowhere.">
      <p style={{ color: 'var(--mk-muted)', lineHeight: 1.7 }}>
        Terms of service will be published before the product is available to
        buy. Until then, what governs the software is what the privacy page
        says about where your audio goes: nowhere.
      </p>
      <p style={{ color: 'var(--mk-muted)', lineHeight: 1.7 }}>
        If you need something in writing before then, write to us and we will
        answer the actual question rather than point at a page.
      </p>
    </Doc>
  );
}
