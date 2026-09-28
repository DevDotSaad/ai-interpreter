/**
 * PRD §10: "/download - latest app version and system requirements."
 *
 * macOS is a stated non-goal for the MVP (§6.2), so it is shown as coming
 * rather than as a link that goes nowhere - a dead download button is worse
 * than an honest absence.
 */
export const metadata = { title: 'Download · AI Interpreter' };

const REQUIREMENTS = [
  ['Operating system', 'Windows 10 (64-bit) or Windows 11'],
  ['Memory', '8 GB RAM. The interpreter runs its models on your machine.'],
  ['Disk', 'About 1 GB for the app and the language models it downloads once.'],
  ['Audio', 'VB-Audio Virtual Cable, so the call app can hear the translated voice.'],
  ['Network', 'Only for sign-in and usage sync. Calls are interpreted offline.'],
];

const STEPS = [
  'Install the app, then sign in with the account you use here.',
  'Install VB-Audio Virtual Cable and restart, so the voice has somewhere to go.',
  'In your call app, set the microphone to CABLE Output and press Start.',
];

export default function DownloadPage() {
  return (
    <>
      <div className="page-head">
        <h1>Download</h1>
        <p className="sub">Version 0.1.0 · Windows</p>
      </div>

      <section className="card">
        <h2 style={{ fontSize: 19, marginBottom: 'var(--s2)' }}>AI Interpreter for Windows</h2>
        <p className="note" style={{ maxWidth: '58ch', marginBottom: 'var(--s5)' }}>
          Speech recognition, translation and the voice all run on your computer.
          No audio and no transcript ever reaches a server.
        </p>
        <div style={{ display: 'flex', gap: 'var(--s4)', alignItems: 'center', flexWrap: 'wrap' }}>
          {/* Disabled, not hidden. There is no installer to serve yet, and a
              button that looks ready and then 404s is worse than one that says
              so. It becomes a real href the day a build is published. */}
          <button className="primary" disabled title="Installer available at launch">
            Download for Windows
          </button>
          <span className="note">Installer available at launch.</span>
          <span className="chip">macOS — coming after Windows</span>
        </div>
      </section>

      <div className="table-head"><h2>Before you start</h2></div>
      <ol className="steps">
        {STEPS.map((s) => <li key={s}>{s}</li>)}
      </ol>

      <div className="table-head"><h2>System requirements</h2></div>
      <table>
        <tbody>
          {REQUIREMENTS.map(([k, v]) => (
            <tr key={k}>
              <td style={{ width: '32%', color: 'var(--muted)' }}>{k}</td>
              <td>{v}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
