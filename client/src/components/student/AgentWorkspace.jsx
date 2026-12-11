import React, { useEffect, useState } from 'react';
import ReactMarkdown from 'react-markdown';

const fields = [
  ['interests', 'Academic interests'],
  ['goals', 'Career and learning goals'],
  ['projects', 'Current projects'],
  ['learning_level', 'Learning level'],
];

export default function AgentWorkspace({ request }) {
  const [open, setOpen] = useState(false);
  const [profile, setProfile] = useState(null);
  const [draft, setDraft] = useState({ enabled: false, opportunities_enabled: false, preferences: {} });
  const [digest, setDigest] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    let initial = true;
    const refresh = async () => {
      try {
        const value = await request('/api/student/agent/overview');
        if (!active) return;
        setProfile(value);
        if (initial) {
          initial = false;
          setDraft(value);
          if (value.opportunities_enabled) {
            try {
              const response = await request('/api/student/agent/opportunities');
              if (active) setDigest(response.answer || '');
            } catch { /* appointment reminders still work */ }
          }
        }
      } catch { if (active && initial) setError('Could not load academic tools.'); }
    };
    refresh();
    const timer = setInterval(refresh, 60000);
    return () => { active = false; clearInterval(timer); };
  }, [request]);

  const save = async (remove = false) => {
    setBusy(true);
    setError('');
    try {
      const value = await request('/api/student/agent/preferences', remove ? { method: 'DELETE' } : {
        method: 'PUT', body: JSON.stringify({
          enabled: draft.enabled,
          opportunities_enabled: draft.opportunities_enabled,
          preferences: draft.preferences,
        }),
      });
      setDraft(value);
      setProfile((previous) => ({ ...previous, ...value }));
      setDigest('');
      if (value.opportunities_enabled) {
        try {
          const response = await request('/api/student/agent/opportunities');
          setDigest(response.answer || '');
        } catch { setError('Preferences saved; opportunity digest is unavailable.'); }
      }
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  };

  const notices = profile?.notices || [];
  return (
    <div className="relative">
      <button type="button" onClick={() => setOpen(!open)} aria-expanded={open}
        className="px-2 py-2 rounded-lg border border-slate-200 bg-white text-xs font-semibold text-blue-900">
        Academic tools {digest && <span className="ml-1 text-green-700">•</span>} {notices.length > 0 && <span className="ml-1 rounded-full bg-blue-100 px-1.5">{notices.length}</span>}
      </button>
      {open && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <section role="dialog" aria-modal="true" aria-label="Academic tools" className="w-full max-w-lg max-h-[90dvh] overflow-y-auto bg-white rounded-2xl shadow-xl p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-slate-900">Your academic workspace</h3>
              <button type="button" onClick={() => setOpen(false)} aria-label="Close academic tools">✕</button>
            </div>
            <section className="space-y-2">
              <h4 className="text-sm font-semibold">Upcoming consultations · next 7 days</h4>
              {!notices.length && <p className="text-xs text-slate-500">No upcoming pending or confirmed requests.</p>}
              {notices.map((n, i) => <div key={i} className="rounded-lg border p-2 text-xs">
                <strong>{n.faculty}</strong> · {n.date} at {n.time} IST · {n.status}
              </div>)}
            </section>
            <section className="border-t pt-3 space-y-2">
              <h4 className="text-sm font-semibold">Personalized memory</h4>
              <p className="text-xs text-slate-500">Optional. Only the academic preferences you explicitly save are remembered across chats. They may be sent to the AI provider; don't enter private data.</p>
              {profile && !profile.ready && <p className="text-xs text-amber-700">Memory storage has not been set up yet. Ask your administrator to enable it.</p>}
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={!!draft.enabled} onChange={e => setDraft({ ...draft, enabled: e.target.checked })}/> Enable memory
              </label>
              {draft.enabled && <>
                {fields.map(([key, label]) => <label key={key} className="block text-xs text-slate-600">
                  {label}<textarea maxLength={300} rows={2} value={draft.preferences?.[key] || ''}
                    onChange={e => setDraft({ ...draft, preferences: { ...draft.preferences, [key]: e.target.value } })}
                    className="mt-1 w-full rounded-lg border border-slate-200 p-2 text-sm"/>
                </label>)}
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={!!draft.opportunities_enabled} onChange={e => setDraft({ ...draft, opportunities_enabled: e.target.checked })}/> Show university opportunity digest on sign-in/open
                </label>
              </>}
              <div className="flex gap-2">
                <button type="button" disabled={busy || !profile?.ready} onClick={() => save(false)} className="px-3 py-2 bg-blue-900 text-white rounded-lg text-xs disabled:opacity-50">Save preferences</button>
                <button type="button" disabled={busy || !profile?.ready} onClick={() => save(true)} className="px-3 py-2 border rounded-lg text-xs disabled:opacity-50">Forget memory</button>
              </div>
            </section>
            {profile?.opportunities_enabled && <section className="border-t pt-3">
              <h4 className="text-sm font-semibold">University opportunity digest</h4>
              <p className="text-xs text-slate-500">Based on university references; verify dates before applying.</p>
              <div className="text-sm whitespace-pre-wrap"><ReactMarkdown components={{ img: () => null, a: ({children}) => <span>{children}</span> }}>{digest || 'Digest is loading or unavailable.'}</ReactMarkdown></div>
            </section>}
            {error && <p role="alert" className="text-xs text-red-600">{error}</p>}
          </section>
        </div>
      )}
    </div>
  );
}
