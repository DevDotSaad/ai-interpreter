import Doc from '../components/marketing/Doc';

export const metadata = { title: 'Languages — AI Interpreter' };

const ROWS = [
  ['French → English', 'Verified', 'ok', 'Measured end to end on real French speech, in both directions, on a real call path.'],
  ['English → French', 'Verified', 'ok', 'The pair the product was built and measured against.'],
  ['English → Spanish', 'Outgoing only', '', 'Spanish → English is not shipped: that model is defective and produces broken sentences.'],
  ['Hindi ⇄ English', 'Unreviewed', '', 'It runs, and it is roughly four of six on our test phrases. No native speaker has reviewed it.'],
  ['English → Arabic', 'Unreviewed', '', 'Runs with glossary protection for product names. Unverified by a native speaker.'],
  ['Urdu', 'Deferred', '', 'Set aside deliberately. It stays benchmarked so the work is not lost, but it is not shipped.'],
];

export default function Page() {
  return (
    <Doc title="Languages"
         lead="Measured status only. A pair appears here as verified when it has been run end to end and checked — not because a model lists the language.">
      <table className="mkLangs">
        <thead><tr><th>Pair</th><th>Status</th><th>What that means</th></tr></thead>
        <tbody>
          {ROWS.map(([pair, status, cls, note]) => (
            <tr key={pair}>
              <td>{pair}</td>
              <td><span className={`mkTag ${cls}`}>{status}</span></td>
              <td style={{ color: 'var(--mk-muted)' }}>{note}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p style={{ color: 'var(--mk-muted)', marginTop: 28, lineHeight: 1.7 }}>
        Two things keep a pair off the verified list: a model that is measurably
        broken, and a model nobody who speaks the language has checked. The
        second is the more common one, and it is why this table is shorter than
        the list of languages the underlying models advertise.
      </p>
    </Doc>
  );
}
