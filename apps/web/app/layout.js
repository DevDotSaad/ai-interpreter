import './globals.css';
import { Inter, Poppins } from 'next/font/google';
import SiteHeader from './components/SiteHeader';

const inter = Inter({ subsets: ['latin', 'latin-ext'], variable: '--font-inter', display: 'swap' });
const poppins = Poppins({ subsets: ['latin', 'latin-ext'], weight: ['500', '600'],
                          variable: '--font-poppins', display: 'swap' });

export const metadata = {
  title: 'AI Interpreter',
  description: 'Real-time interpreting for online calls, processed on your own machine.',
};

export default function RootLayout({ children }) {
  return (
    <html lang="en" className={`${inter.variable} ${poppins.variable}`} suppressHydrationWarning>
      <body>
        {/* Theme before first paint, so a light-theme user never sees a navy
            flash. Reads the same key the overlay writes, so a machine that
            prefers light gets light in both. */}
        <script dangerouslySetInnerHTML={{ __html:
          `try{var t=localStorage.getItem('theme');if(t==='light')document.documentElement.setAttribute('data-theme','light');}catch(e){}` }} />
        <SiteHeader />
        <main className="wrap">{children}</main>
      </body>
    </html>
  );
}
