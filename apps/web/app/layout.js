import './globals.css';
import { Inter, Poppins, Source_Serif_4 } from 'next/font/google';
import Rail from './components/Rail';

// next/font downloads these at BUILD time and serves them from our own origin,
// so a running page makes no request to Google. All three are SIL OFL.
const inter = Inter({ subsets: ['latin', 'latin-ext'], variable: '--font-inter', display: 'swap' });
const poppins = Poppins({ subsets: ['latin', 'latin-ext'], weight: ['500', '600'],
                          variable: '--font-poppins', display: 'swap' });
// Transcripts only. A record of what someone said is a document, and reads
// like one - see /history.
// Variable font: no weight list, or next/font cannot resolve the axes.
const serif = Source_Serif_4({ subsets: ['latin', 'latin-ext'],
                               style: ['normal', 'italic'],
                               variable: '--font-serif', display: 'swap' });

export const metadata = {
  title: 'AI Interpreter',
  description: 'Real-time interpreting for online calls, processed on your own machine.',
};

export default function RootLayout({ children }) {
  return (
    <html lang="en" className={`${inter.variable} ${poppins.variable} ${serif.variable}`}
          suppressHydrationWarning>
      <body>
        {/* Light is the default on web. Only an explicit choice makes it dark,
            so a first visit never flashes navy on its way to white. */}
        <script dangerouslySetInnerHTML={{ __html:
          `try{if(localStorage.getItem('web-theme')==='dark')document.documentElement.setAttribute('data-theme','dark');}catch(e){}` }} />
        <div className="shell">
          <Rail />
          <div className="content"><main className="wrap">{children}</main></div>
        </div>
      </body>
    </html>
  );
}
