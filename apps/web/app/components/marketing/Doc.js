'use client';

import { Footer, Nav } from './Chrome';

/**
 * The wrapper every docs page uses.
 *
 * `docs` swaps the marketing palette for the app's theme tokens, so these pages
 * follow the light/dark toggle while the home page stays dark. They are read
 * rather than looked at, and a wall of dark prose is harder work than the same
 * words on paper.
 */
export default function Doc({ title, lead, children }) {
  return (
    <div className="site docs">
      <Nav />
      <div className="mkWrap" style={{ paddingTop: 64, paddingBottom: 24, maxWidth: 760 }}>
        <h1 className="mkTitle" style={{ fontSize: 'clamp(30px, 3.6vw, 44px)' }}>{title}</h1>
        {lead ? <p className="mkLead">{lead}</p> : null}
      </div>
      <div className="mkWrap" style={{ paddingBottom: 72, maxWidth: 760 }}>{children}</div>
      <Footer />
    </div>
  );
}
