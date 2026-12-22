// Price alerts: preview, read what you agree to, create. Private, so it needs an access key on a shared server.
import { Trash2 } from 'lucide-react'
import { useRef, useState } from 'react'
import { api, ApiError, setAccessToken, type AlertIn, type AlertMessage, type AlertPreview, type AlertRow, type AlertRule } from '../api'
import { useT } from '../i18n'

export default function Alerts() {
  const { t, num } = useT()
  const [key, setKey] = useState('')
  const [signedIn, setSignedIn] = useState(false)
  const [rows, setRows] = useState<AlertRow[]>([])
  const [msgs, setMsgs] = useState<AlertMessage[]>([])
  const [mail, setMail] = useState(false)
  const [kind, setKind] = useState<AlertRule['kind']>('cheapest_window')
  const [value, setValue] = useState('3')
  const [channel, setChannel] = useState<AlertIn['channel']>('inbox')
  const [target, setTarget] = useState('')
  const [pre, setPre] = useState<AlertPreview | null>(null)
  const [agreed, setAgreed] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const once = useRef('')
  const guard = async (f: () => Promise<void>) => {
    setBusy(true); setErr(null)
    try { await f() } catch (e) { setErr(e instanceof ApiError ? [e.message, e.nextStep].filter(Boolean).join('. ') : String(e)) } finally { setBusy(false) }
  }
  const load = async (tryKey?: string) => { const p = (await api.alerts(tryKey)).payload; if (tryKey) setAccessToken(tryKey); setRows(p.alerts); setMsgs(p.messages); setMail(p.email_available); setSignedIn(true) }
  const n = Number(value.replace(',', '.'))
  const body = (): AlertIn => ({ rule: kind === 'cheapest_window' ? { kind, window_hours: n } : { kind, limit_c_per_kwh: n }, channel, target: channel === 'inbox' ? null : target })
  const changed = <T,>(set: (v: T) => void) => (v: T) => { set(v); setPre(null); setAgreed(false) }
  const say = (r: AlertRule) => r.kind === 'cheapest_window' ? t('Every day: the cheapest {x} hours', { x: num(r.window_hours ?? 3, r.window_hours && r.window_hours % 1 ? 1 : 0) })
    : t(r.kind === 'price_below' ? 'Price below {x} c/kWh' : 'Price above {x} c/kWh', { x: num(r.limit_c_per_kwh ?? 0, 1) })
  return (
    <section className="page-section">
      <h2>{t('Tell me when electricity is cheap')}</h2>
      {!signedIn ? (
        <form className="fields" onSubmit={(e) => { e.preventDefault(); void guard(async () => { await load(key) }) }}>
          <p>{t('Alerts belong to one person, so they need an access key. Whoever runs this server can make one with the command below. The key is forgotten when you close the page.')}</p>
          <p><code>uv run nordgrid-admin token-create --tenant me</code></p>
          <label>{t('Access key')}<input type="password" autoComplete="off" required value={key} onChange={(e) => setKey(e.target.value)} /></label>
          <button className="verdict-btn" disabled={busy}>{t('Open my alerts')}</button>
        </form>
      ) : (
        <>
          <form className="fields" onSubmit={(e) => { e.preventDefault(); void guard(async () => { setPre((await api.alertPreview(body())).payload); setAgreed(false); once.current = crypto.randomUUID() }) }}>
            <label>{t('Tell me')}<select value={kind} onChange={(e) => { changed(setKind)(e.target.value as AlertRule['kind']); setValue(e.target.value === 'cheapest_window' ? '3' : e.target.value === 'price_below' ? '8' : '25') }}>
              <option value="cheapest_window">{t('the cheapest hours, every day')}</option><option value="price_below">{t('when the price goes below')}</option><option value="price_above">{t('when the price goes above')}</option></select></label>
            <label>{t(kind === 'cheapest_window' ? 'Length' : 'Limit, everything included')}<span><input type="text" inputMode="decimal" required pattern="-?[0-9]+([.,][0-9]+)?" value={value} onChange={(e) => changed(setValue)(e.target.value)} /> {kind === 'cheapest_window' ? 'h' : 'c/kWh'}</span></label>
            <label>{t('Where')}<select value={channel} onChange={(e) => changed(setChannel)(e.target.value as AlertIn['channel'])}>
              <option value="inbox">{t('on this page')}</option><option value="ntfy">{t('to my phone (ntfy)')}</option>{mail && <option value="email">{t('by email')}</option>}</select></label>
            {channel !== 'inbox' && <label>{t(channel === 'ntfy' ? 'ntfy topic (long and random)' : 'Email address')}<input type="text" required value={target} onChange={(e) => changed(setTarget)(e.target.value)} /></label>}
            <button className="verdict-btn" disabled={busy}>{t('Preview')}</button>
          </form>
          {pre && <div className="consent" aria-live="polite">
            <p>{t('This would have fired on {a} of the last {b} days.', { a: pre.would_have_fired_days, b: pre.of_days })}</p>
            {pre.example && <blockquote><b>{pre.example.title}</b><br />{pre.example.body}</blockquote>}
            <label className="check"><input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} /><span lang="en">{pre.consent_text}</span></label>
            <button className="verdict-btn" disabled={!agreed || busy} onClick={() => void guard(async () => { await api.alertCreate({ ...body(), consent: true, confirmation_token: pre.confirmation_token }, once.current); setPre(null); await load() })}>{t('Create this alert')}</button>
          </div>}
          {rows.length > 0 && <ul className="plain alert-list">{rows.map((r) => <li key={r.alert_id}><span>{say(r.rule)}{r.channel !== 'inbox' && `, ${r.channel}`}</span>
            <button className="tok" disabled={busy} aria-label={t('Delete this alert: {x}', { x: say(r.rule) })} onClick={() => void guard(async () => { await api.alertDelete(r.alert_id); await load() })}><Trash2 size={15} /></button></li>)}</ul>}
          {msgs.length > 0 && <><h3>{t('Messages')}</h3><ul className="plain">{msgs.slice(0, 10).map((m) => <li key={m.id}><b>{m.title}</b> {m.body}</li>)}</ul></>}
          {rows.length > 0 && msgs.length === 0 && <p className="small">{t('No messages yet. Prices are checked every 15 minutes while the worker runs.')}</p>}
        </>
      )}
      {err && <p className="warn" role="alert">{err}</p>}
    </section>
  )
}
