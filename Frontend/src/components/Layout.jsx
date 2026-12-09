import { useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import { useAuth } from '../AuthContext';
import { useNotifications } from '../notifications';
import NotificationProvider from './NotificationProvider';
import { API_URL } from '../api';
import './dashboard-theme.css';

const links = [
  ['/dashboard', 'Overview', 'overview'],
  ['/add-record', 'Add a record', 'add'],
  ['/transactions', 'Transactions', 'transactions'],
  ['/savings-goals', 'Savings goals', 'goals'],
  ['/debts', 'Debts & loans', 'debts'],
  ['/investments', 'Investments', 'investments'],
  ['/notifications', 'Notifications', 'notifications'],
  ['/reports', 'Reports', 'reports'],
  ['/security', 'Security', 'security'],
];
const paths = {
  overview: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  add: 'M12 5v14 M5 12h14',
  transactions: 'M4 7h16 M16 3l4 4-4 4 M20 17H4 M8 13l-4 4 4 4',
  goals: 'M12 3a9 9 0 1 0 9 9 9 9 0 0 0-9-9z M12 7a5 5 0 1 0 5 5 5 5 0 0 0-5-5z M12 11v2',
  debts: 'M3 7h18v13H3z M7 7V4h10v3 M7 12h4 M7 16h7',
  investments: 'M3 17l6-6 4 3 8-9 M15 5h6v6',
  notifications: 'M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9 M10 21h4',
  reports: 'M4 3v18h17 M8 16v-5 M13 16V6 M18 16V9',
  security: 'M12 3l8 3v6c0 5-8 9-8 9s-8-4-8-9V6z M9 12l2 2 4-4',
  admin: 'M12 3l8 3v6c0 5-8 9-8 9s-8-4-8-9V6z M9 12l2 2 4-4',
  logout: 'M10 4H4v16h6 M9 12h12 M17 8l4 4-4 4',
};
function NavIcon({ name }) {
  return <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name]} /></svg>;
}
function Shell() {
  const { user, logout } = useAuth();
  const { unread } = useNotifications();
  const [theme, setTheme] = useState(() => localStorage.getItem('bb_theme') === 'dark' ? 'dark' : 'light');
  const [density, setDensity] = useState(() => localStorage.getItem('bb_density') === 'compact' ? 'compact' : 'comfortable');
  const name = user.name || user.email || 'Account';
  const initials = name.trim().split(/\s+/).slice(0, 2).map((part) => part[0]?.toUpperCase()).join('') || 'B';
  return (
    <div className="shell bb-shell" data-theme={theme} data-density={density}>
      <aside className="sidebar bb-sidebar">
        <NavLink className="bb-brand" to="/dashboard" aria-label="BudgetBuddy overview"><span className="bb-brand-mark">B</span><span>budgetbuddy<small>YOUR MONEY, YOUR PLAN.</small></span></NavLink>
        <nav aria-label="Account navigation">
          <span className="bb-nav-label">WORKSPACE</span>
          {links.map(([to, label, icon]) => (
            <NavLink key={to} to={to} end={to === '/dashboard'}>
              <span className="bb-nav-item"><NavIcon name={icon} />{label}</span>
              {to === '/notifications' && unread > 0 && <span className="nav-badge" aria-label={`${unread} unread`}>{unread > 99 ? '99+' : unread}</span>}
            </NavLink>
          ))}
          {user.is_staff && <a href={`${API_URL || 'http://127.0.0.1:8000'}/admin/`} target="_blank" rel="noreferrer"><span className="bb-nav-item"><NavIcon name="admin" />Administration</span></a>}
        </nav>
        <div className="bb-sidebar-note"><span aria-hidden="true">✳</span><strong>Small steps add up.</strong><small>Spend with intention. Save with confidence.</small></div>
        <section className="bb-display-settings" aria-label="Display settings">
          <strong>Display</strong>
          <label>
            <span>Dark theme</span>
            <input
              type="checkbox"
              checked={theme === 'dark'}
              onChange={(event) => {
                const nextTheme = event.target.checked ? 'dark' : 'light';
                localStorage.setItem('bb_theme', nextTheme);
                setTheme(nextTheme);
              }}
            />
          </label>
          <label>
            <span>Compact layout</span>
            <input
              type="checkbox"
              checked={density === 'compact'}
              onChange={(event) => {
                const nextDensity = event.target.checked ? 'compact' : 'comfortable';
                localStorage.setItem('bb_density', nextDensity);
                setDensity(nextDensity);
              }}
            />
          </label>
        </section>
        <div className="sidebar-user bb-sidebar-user">
          <div className="bb-user-info"><span className="bb-avatar" aria-hidden="true">{initials}</span><div><strong title={name}>{name}</strong><small title={user.email}>{user.email}</small></div></div>
          <button type="button" onClick={logout}><NavIcon name="logout" /> Log out</button>
        </div>
      </aside>
      <main className="content bb-content"><Outlet /></main>
    </div>
  );
}
export default function Layout() {
  return <NotificationProvider><Shell /></NotificationProvider>;
}
