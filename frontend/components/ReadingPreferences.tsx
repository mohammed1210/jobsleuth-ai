'use client';

import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { supabase } from '@/lib/supabaseClient';
import type { User } from '@supabase/supabase-js';

const colours = {
  default: 'Site colours',
  cream: 'Brown on cream',
  sky: 'Navy on pale blue',
  dark: 'White on charcoal',
  contrast: 'Black on white',
};
const avatars = { none: '', Fox: '🦊', Owl: '🦉', Cat: '🐱', Leaf: '🌿', Sun: '☀️' };
const defaults = { colour: 'default', size: '100', spaced: false, avatar: 'none' };
type Preferences = typeof defaults;
const guestKey = 'jobsleuth:reading';

function readPreferences(user: User | null): Preferences {
  try {
    const data = user ? user.user_metadata.reading : JSON.parse(localStorage.getItem(guestKey) || '{}');
    return {
      colour: Object.keys(colours).includes(data.colour) ? data.colour : defaults.colour,
      size: ['100', '112', '125'].includes(data.size) ? data.size : defaults.size,
      spaced: data.spaced === true,
      avatar: Object.keys(avatars).includes(data.avatar) ? data.avatar : defaults.avatar,
    };
  } catch {
    return defaults;
  }
}

const ReadingContext = createContext<{
  user: User | null | undefined;
  saved: Preferences;
  setSaved: (value: Preferences) => void;
}>({ user: undefined, saved: defaults, setSaved: () => {} });

function apply(p: Preferences) {
  const root = document.documentElement;
  root.dataset.reading = p.colour;
  root.dataset.spaced = String(p.spaced);
  root.style.fontSize = p.size === '100' ? '' : p.size + '%';
}

export function ReadingProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>();
  const [saved, setSaved] = useState(defaults);
  useEffect(() => {
    function load(next: User | null) {
      setUser(next);
      setSaved(readPreferences(next));
    }
    if (!supabase) return load(null);
    const { data } = supabase.auth.onAuthStateChange((_, session) => load(session?.user ?? null));
    return () => data.subscription.unsubscribe();
  }, []);
  useEffect(() => apply(saved), [saved]);
  return <ReadingContext.Provider value={{ user, saved, setSaved }}>{children}</ReadingContext.Provider>;
}

export function AccountAvatar() {
  const { saved } = useContext(ReadingContext);
  return <span aria-hidden="true">{avatars[saved.avatar as keyof typeof avatars]}</span>;
}

export function ReadingSettings() {
  const { user, saved, setSaved } = useContext(ReadingContext);
  if (user === undefined) return null;
  return <SettingsForm key={user?.id ?? 'guest'} signedIn={!!user} saved={saved} onSave={setSaved} />;
}

function SettingsForm({ signedIn, saved, onSave }: {
  signedIn: boolean;
  saved: Preferences;
  onSave: (p: Preferences) => void;
}) {
  const [draft, setDraft] = useState<Preferences | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const current = draft ?? saved;
  useEffect(() => {
    apply(current);
    return () => apply(saved);
  }, [current, saved]);

  function change(update: Partial<Preferences>) {
    setMessage('');
    setDraft({ ...current, ...update });
  }

  async function save() {
    setBusy(true);
    try {
      if (signedIn && supabase) {
        const { error } = await supabase.auth.updateUser({ data: { reading: current } });
        if (error) throw error;
      } else {
        localStorage.setItem(guestKey, JSON.stringify(current));
        onSave(current);
      }
      setDraft(null);
      setMessage(signedIn ? 'Saved to your profile.' : 'Saved in this browser.');
    } catch {
      setMessage('Could not save your choices. Please try again.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card p-5 sm:p-8" aria-labelledby="reading-title">
      <h2 id="reading-title" className="text-2xl font-bold">Reading preferences and avatar</h2>
      <p className="mt-2 text-gray-700">Try your settings on this page. {signedIn
        ? 'Save them to your profile to use them across JobSleuth.'
        : 'Guest settings are saved in this browser. Sign in to set up your profile.'}</p>
      <fieldset disabled={busy} className="mt-5 grid min-w-0 gap-5">
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="font-semibold">Text and background
            <select className="input-modern mt-2 w-full" value={current.colour} onChange={e => change({ colour: e.target.value })}>
              {Object.entries(colours).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select>
          </label>
          <label className="font-semibold">Text size
            <select className="input-modern mt-2 w-full" value={current.size} onChange={e => change({ size: e.target.value })}>
              {['100', '112', '125'].map(size => <option key={size} value={size}>{size}%</option>)}
            </select>
          </label>
        </div>
        <label className="flex items-center gap-3">
          <input type="checkbox" className="h-5 w-5 shrink-0" checked={current.spaced} onChange={e => change({ spaced: e.target.checked })} />
          Extra space between letters, words and lines
        </label>
        <fieldset className="min-w-0">
          <legend className="mb-2 font-semibold">Account avatar</legend>
          <div className="flex flex-wrap gap-2">
            {Object.entries(avatars).map(([name, icon]) => (
              <label key={name} className="flex cursor-pointer items-center gap-2 rounded-xl border p-3">
                <input type="radio" name="avatar" checked={current.avatar === name} onChange={() => change({ avatar: name })} />
                <span aria-hidden="true">{icon}</span>{icon ? name : 'None'}
              </label>
            ))}
          </div>
        </fieldset>
        <div className="flex flex-wrap gap-3">
          <button type="button" className="btn-primary" onClick={save}>{busy ? 'Saving…' : 'Save preferences'}</button>
          <button type="button" className="btn-secondary" onClick={() => change(defaults)}>Reset to defaults</button>
          {draft && <button type="button" className="underline" onClick={() => { setDraft(null); setMessage(''); }}>Cancel</button>}
        </div>
      </fieldset>
      <p role="status" className="mt-2">{message}</p>
    </section>
  );
}
