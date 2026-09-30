import Link from 'next/link';
import Doc from '../components/marketing/Doc';
import { PLANS } from '../../lib/plans';

export const metadata = { title: 'Pricing — AI Interpreter' };

export default function Page() {
  return (
    <Doc title="Pricing"
         lead="You pay for the minutes routed to the cloud. Local captions and translation cost nothing to run, so they are the generous part of every plan.">
      <div className="mkPlans">
        {Object.entries(PLANS).map(([key, p]) => (
          <article className="mkPlan" key={key}>
            <h3>{p.name}</h3>
            <div className="price">
                        <span>{p.price.split('/')[0]}</span>
                        {p.price.includes('/')
                          ? <span className="per">/{p.price.split('/')[1]}</span> : null}
                      </div>
            <div className="mins">{p.minutes.toLocaleString()} conversation minutes a month</div>
            <p className="inc">{p.includes}</p>
            {key === 'free'
              ? <Link href="/signup" className="mkBtn">Start free</Link>
              : <button className="mkBtn" disabled>Coming at launch</button>}
          </article>
        ))}
      </div>
      <div className="mkLater">
        <strong style={{ color: 'var(--mk-fg)' }}>Teams</strong>
        <span>— later. Shared billing and per-seat minutes are not built yet.</span>
      </div>
      <p style={{ color: 'var(--mk-muted)', marginTop: 28, lineHeight: 1.7 }}>
        These prices are provisional, in the PRD's own words: real cost per
        conversation minute has to be calculated for each pipeline before launch.
        A conversation minute is a minute of a session running, counted while it
        is not paused.
      </p>
    </Doc>
  );
}
