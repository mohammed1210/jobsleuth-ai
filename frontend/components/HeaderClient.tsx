'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { getSupabaseClient, isSupabaseConfigured } from '@/lib/supabaseClient';

const navItems = [
  { href: '/', label: 'Home' },
  { href: '/apply/vacancy', label: 'Apply' },
  { href: '/apply', label: 'Evidence' },
  { href: '/jobs', label: 'Jobs' },
  { href: '/saved', label: 'Saved' },
  { href: '/pricing', label: 'Pricing' },
  { href: '/account', label: 'Account' },
];

export default function HeaderClient() {
  const [signedIn, setSignedIn] = useState(false);

  useEffect(() => {
    if (!isSupabaseConfigured()) return;
    const supabase = getSupabaseClient();
    supabase.auth.getSession().then(({ data }) => {
      setSignedIn(!!data.session);
    });
    const { data: listener } = supabase.auth.onAuthStateChange((_event, session) => {
      setSignedIn(!!session);
    });
    return () => {
      listener?.subscription.unsubscribe();
    };
  }, []);

  const handleSignOut = async () => {
    if (!isSupabaseConfigured()) return;
    const supabase = getSupabaseClient();
    await supabase.auth.signOut();
    setSignedIn(false);
  };

  return (
    <header className="sticky top-0 z-50 glass border-b border-white/20 shadow-sm">
      <nav aria-label="Main navigation" className="max-w-7xl mx-auto flex items-center justify-between gap-2 px-3 py-4 sm:px-6">
        <div className="flex items-center space-x-8">
          <Link href="/" className="flex items-center space-x-2 group">
            <div className="w-8 h-8 rounded-lg bg-gradient-ai flex items-center justify-center shadow-glow transition-transform group-hover:scale-110">
              <span className="text-white font-bold text-lg">JS</span>
            </div>
            <span className="text-xl font-bold bg-gradient-ai bg-clip-text text-transparent">JobSleuth</span>
            <span className="text-xs px-2 py-0.5 bg-gradient-ai text-white rounded-full font-medium shadow-sm">AI</span>
          </Link>
          <div className="hidden lg:flex items-center space-x-5">
            {navItems.map((item) => (
              <Link key={item.href} href={item.href} className="text-gray-700 hover:text-brand-600 font-medium transition-colors">{item.label}</Link>
            ))}
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-2 sm:gap-4">
          <details
            className="relative lg:hidden"
            onKeyDown={(event) => {
              if (event.key !== 'Escape' || !event.currentTarget.open) return;
              event.currentTarget.open = false;
              event.currentTarget.querySelector('summary')?.focus();
            }}
          >
            <summary className="flex min-h-11 cursor-pointer list-none items-center rounded-lg px-2 font-medium text-gray-700 hover:text-brand-600">
              Menu
            </summary>
            <div className="absolute right-0 top-full mt-2 w-44 rounded-xl border bg-white p-1 shadow-lg">
              {navItems.map((item) => (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={(event) => event.currentTarget.closest('details')?.removeAttribute('open')}
                  className="flex min-h-11 items-center rounded-lg px-3 font-medium text-gray-700 hover:bg-gray-50 hover:text-brand-600"
                >
                  {item.label}
                </Link>
              ))}
            </div>
          </details>
          {signedIn ? (
            <button onClick={handleSignOut} className="text-gray-600 hover:text-gray-900 font-medium transition-colors">Sign out</button>
          ) : (
            <>
              <Link href="/login" className="text-gray-700 hover:text-brand-600 font-medium transition-colors">Sign in</Link>
              <Link href="/pricing" className="hidden sm:inline-flex px-4 py-2 bg-gradient-ai text-white rounded-lg font-semibold shadow-sm hover:shadow-ai transition-all duration-200 hover:-translate-y-0.5">Get Started</Link>
            </>
          )}
        </div>
      </nav>
    </header>
  );
}
