import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, errorMessages } from '../api';
import { useAuth } from '../AuthContext';

function formatDateTime(value) {
  return new Date(value).toLocaleString('en-IN', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

export default function Security() {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const [sessions, setSessions] = useState(null);
  const [history, setHistory] = useState(null);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(null);
  const [passwordValues, setPasswordValues] = useState({
    current_password: '',
    new_password: '',
    confirm_password: '',
  });
  const [passwordError, setPasswordError] = useState('');
  const [passwordMessage, setPasswordMessage] = useState('');

  const load = useCallback(() => Promise.all([
    api('/sessions/'),
    api('/login-history/'),
  ]).then(([activeSessions, loginHistory]) => {
    setSessions(activeSessions);
    setHistory(loginHistory);
    setError('');
  }).catch((e) => {
    setError(errorMessages(e).join(' '));
  }), []);
  useEffect(() => { load(); }, [load]);

  const revokeSession = async (sessionId) => {
    setBusy(sessionId);
    setError('');
    try {
      const result = await api(`/sessions/${sessionId}/`, { method: 'DELETE' });
      if (result.revoked_current) {
        await logout();
        navigate('/login', { replace: true });
        return;
      }
      setMessage('Session revoked.');
      await load();
    } catch (e) {
      setError(errorMessages(e).join(' '));
    } finally {
      setBusy(null);
    }
  };

  const revokeOthers = async () => {
    setBusy('others');
    setError('');
    try {
      const result = await api('/sessions/others/', { method: 'DELETE' });
      setMessage(`${result.revoked_count} other session${result.revoked_count === 1 ? '' : 's'} revoked.`);
      await load();
    } catch (e) {
      setError(errorMessages(e).join(' '));
    } finally {
      setBusy(null);
    }
  };

  const changePassword = async (event) => {
    event.preventDefault();
    if (busy !== null) return;
    setBusy('password');
    setPasswordError('');
    setPasswordMessage('');
    try {
      const result = await api('/change-password/', { method: 'POST', body: passwordValues });
      setPasswordValues({ current_password: '', new_password: '', confirm_password: '' });
      setPasswordMessage(result.detail);
    } catch (e) {
      setPasswordError(errorMessages(e).join(' '));
    } finally {
      setBusy(null);
    }
  };

  if (!sessions || !history) return error ? <p className="alert error">{error}</p> : <p>Loading…</p>;

  return (
    <>
      <header className="page-header">
        <div>
          <p className="eyebrow">Account access</p>
          <h1>Security</h1>
        </div>
        {sessions.length > 1 && (
          <button type="button" className="ghost" disabled={busy !== null} onClick={revokeOthers}>
            {busy === 'others' ? 'Revoking…' : 'Revoke all other sessions'}
          </button>
        )}
      </header>

      {message && <p className="alert info">{message}</p>}
      {error && <p className="alert error">{error}</p>}

      <section className="bb-security-section">
        <div>
          <h2>Change password</h2>
          <p>Verify your current password and choose a new password for this account.</p>
        </div>
        {passwordMessage && <p className="alert info" role="status">{passwordMessage}</p>}
        {passwordError && <p className="alert error" role="alert">{passwordError}</p>}
        <form className="bb-security-card bb-security-password" onSubmit={changePassword}>
          <label>Current password
            <input
              type="password"
              name="current_password"
              autoComplete="current-password"
              value={passwordValues.current_password}
              onChange={(event) => setPasswordValues({ ...passwordValues, current_password: event.target.value })}
              disabled={busy !== null}
              required
            />
          </label>
          <label>New password
            <input
              type="password"
              name="new_password"
              autoComplete="new-password"
              value={passwordValues.new_password}
              onChange={(event) => setPasswordValues({ ...passwordValues, new_password: event.target.value })}
              disabled={busy !== null}
              required
            />
          </label>
          <label>Confirm new password
            <input
              type="password"
              name="confirm_password"
              autoComplete="new-password"
              value={passwordValues.confirm_password}
              onChange={(event) => setPasswordValues({ ...passwordValues, confirm_password: event.target.value })}
              disabled={busy !== null}
              required
            />
          </label>
          <button type="submit" disabled={busy !== null}>
            {busy === 'password' ? 'Updating…' : 'Change password'}
          </button>
        </form>
      </section>

      <section className="bb-security-section">
        <div>
          <h2>Active sessions</h2>
          <p>These devices can access your account. Revoking a session signs that device out.</p>
        </div>
        {sessions.length === 0 ? (
          <p className="bb-security-empty">No active sessions found.</p>
        ) : (
          <div className="bb-security-list">
            {sessions.map((session) => (
              <article className="bb-security-card" key={session.id}>
                <div className="bb-security-card-heading">
                  <strong>{session.is_current ? 'This device' : 'Signed-in device'}</strong>
                  {session.is_current && <span className="bb-current-session">Current</span>}
                </div>
                <dl>
                  <div><dt>Last active</dt><dd>{session.last_used_at ? formatDateTime(session.last_used_at) : 'Unknown'}</dd></div>
                  <div><dt>Signed in</dt><dd>{formatDateTime(session.created_at)}</dd></div>
                  <div><dt>IP address</dt><dd>{session.ip_address || 'Unavailable'}</dd></div>
                  <div><dt>Browser / device</dt><dd>{session.user_agent || 'Details unavailable'}</dd></div>
                </dl>
                <button
                  type="button"
                  className="ghost"
                  disabled={busy !== null}
                  onClick={() => revokeSession(session.id)}
                >
                  {busy === session.id ? 'Revoking…' : 'Revoke session'}
                </button>
              </article>
            ))}
          </div>
        )}
      </section>

      <section className="bb-security-section">
        <div>
          <h2>Login history</h2>
          <p>Successful sign-ins, up to the latest 100 events. IP addresses are recorded as seen by the server.</p>
        </div>
        {history.length === 0 ? (
          <p className="bb-security-empty">No login history available.</p>
        ) : (
          <div className="bb-security-list">
            {history.map((event) => (
              <article className="bb-security-history" key={event.id}>
                <strong>{formatDateTime(event.created_at)}</strong>
                <span>IP: {event.ip_address || 'Unavailable'}</span>
                <small>{event.user_agent || 'Browser details unavailable'}</small>
              </article>
            ))}
          </div>
        )}
      </section>
    </>
  );
}
