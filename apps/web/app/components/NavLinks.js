'use client';
import { usePathname } from 'next/navigation';
import Link from 'next/link';

// The seven routes PRD §10 specifies, in its order.
export const LINKS = [
  { href: '/dashboard', label: 'Dashboard' },
  { href: '/usage', label: 'Usage' },
  { href: '/history', label: 'History' },
  { href: '/billing', label: 'Billing' },
  { href: '/download', label: 'Download' },
  { href: '/settings', label: 'Settings' },
  { href: '/profile', label: 'Profile' },
];

export default function NavLinks() {
  const path = usePathname();
  return (
    <nav className="navlinks">
      {LINKS.map((l) => (
        <Link key={l.href} href={l.href} className={path === l.href ? 'on' : ''}>{l.label}</Link>
      ))}
    </nav>
  );
}
