import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, errorMessages } from '../api';
import { money } from '../utils';

function localToday() {
  const date = new Date();
  date.setMinutes(date.getMinutes() - date.getTimezoneOffset());
  return date.toISOString().slice(0, 10);
}

export default function SavingsGoals() {
  const [goals, setGoals] = useState(null);
  const [challenges, setChallenges] = useState(null);
  const [amounts, setAmounts] = useState({});
  const [tags, setTags] = useState({});
  const [challengeForm, setChallengeForm] = useState({
    goal_id: '',
    starting_amount: '',
    start_date: localToday(),
  });
  const [busyWeek, setBusyWeek] = useState(null);
  const [busyChallenge, setBusyChallenge] = useState(false);
  const [msg, setMsg] = useState(null);

  const load = useCallback(() => Promise.all([
    api('/savings-goals/'),
    api('/savings-challenges/'),
  ]).then(([goalData, challengeData]) => {
    setGoals(goalData);
    setChallenges(challengeData);
  }), []);
  useEffect(() => { load(); }, [load]);

  const contribute = async (goal) => {
    try {
      const res = await api(`/savings-goals/${goal.id}/contribute/`, {
        method: 'POST',
        body: {
          amount: amounts[goal.id],
          tags: (tags[goal.id] || '').split(',').map((tag) => tag.trim()).filter(Boolean),
        },
      });
      setMsg({ type: 'info', text: res.detail });
      setAmounts({ ...amounts, [goal.id]: '' });
      setTags({ ...tags, [goal.id]: '' });
      await load();
    } catch (e) {
      setMsg({ type: 'error', text: errorMessages(e).join(' ') });
    }
  };

  const createChallenge = async (event) => {
    event.preventDefault();
    setBusyChallenge(true);
    try {
      await api('/savings-challenges/', { method: 'POST', body: challengeForm });
      setMsg({ type: 'info', text: 'Your 52-week savings challenge has started.' });
      setChallengeForm({ goal_id: '', starting_amount: '', start_date: localToday() });
      await load();
    } catch (e) {
      setMsg({ type: 'error', text: errorMessages(e).join(' ') });
    } finally {
      setBusyChallenge(false);
    }
  };

  const completeWeek = async (challenge, weekNumber) => {
    const key = `${challenge.id}-${weekNumber}`;
    setBusyWeek(key);
    try {
      await api(`/savings-challenges/${challenge.id}/weeks/${weekNumber}/complete/`, { method: 'POST' });
      setMsg({ type: 'info', text: `Week ${weekNumber} was added to ${challenge.goal_name}.` });
      await load();
    } catch (e) {
      setMsg({ type: 'error', text: errorMessages(e).join(' ') });
    } finally {
      setBusyWeek(null);
    }
  };

  if (!goals || !challenges) return <p>Loading…</p>;
  const active = goals.filter((g) => g.status === 'active');
  const completed = goals.filter((g) => g.status === 'completed');
  const linkedGoalIds = new Set(challenges.map((challenge) => challenge.goal_id));
  const challengeGoals = active.filter((goal) => !linkedGoalIds.has(goal.id));

  return (
    <>
      <header className="page-header">
        <h1>Savings goals</h1>
        <Link className="btn" to="/add-record?record_type=goal">＋ Create a goal</Link>
      </header>

      {msg && <p className={`alert ${msg.type}`}>{msg.text}</p>}

      <section className="bb-challenge-section">
        <div className="bb-challenge-heading">
          <div>
            <h2>52-week savings challenge</h2>
            <p>Save your starting amount in week 1, twice that in week 2, and increase by the same amount each week.</p>
          </div>
        </div>

        {challengeGoals.length > 0 ? (
          <form className="bb-challenge-create" onSubmit={createChallenge}>
            <label>
              Link to savings goal
              <select
                required
                value={challengeForm.goal_id}
                onChange={(event) => setChallengeForm({ ...challengeForm, goal_id: event.target.value })}
              >
                <option value="">Choose an active goal</option>
                {challengeGoals.map((goal) => (
                  <option key={goal.id} value={goal.id}>
                    {goal.name} · {money(goal.remaining_amount)} remaining
                  </option>
                ))}
              </select>
            </label>
            <label>
              Week 1 amount
              <input
                type="number"
                min="0.01"
                step="0.01"
                required
                value={challengeForm.starting_amount}
                onChange={(event) => setChallengeForm({ ...challengeForm, starting_amount: event.target.value })}
                placeholder="e.g. 10.00"
              />
            </label>
            <label>
              Start date
              <input
                type="date"
                required
                value={challengeForm.start_date}
                onChange={(event) => setChallengeForm({ ...challengeForm, start_date: event.target.value })}
              />
            </label>
            <button type="submit" disabled={busyChallenge}>
              {busyChallenge ? 'Starting…' : 'Start challenge'}
            </button>
          </form>
        ) : (
          <p className="bb-challenge-note">
            Create an active savings goal with enough remaining balance to start a challenge.
          </p>
        )}

        {challenges.length === 0 ? (
          <p className="bb-challenge-note">Each weekly check-in is recorded as a contribution to its linked goal. You can catch up on any week that has already started.</p>
        ) : (
          <div className="bb-challenge-list">
            {challenges.map((challenge) => {
              const savedWeeks = new Map(challenge.weeks.map((week) => [week.week_number, week]));
              return (
                <article className="bb-challenge-card" key={challenge.id}>
                  <header>
                    <div>
                      <h3>{challenge.goal_name}</h3>
                      <small>Started {challenge.start_date} · Week 52 target {money(Number(challenge.starting_amount) * 52)}</small>
                    </div>
                    <strong>{challenge.completed_weeks}/52 weeks</strong>
                  </header>
                  <div className="bb-challenge-progress">
                    <span style={{ width: `${challenge.progress_percent}%` }} />
                  </div>
                  <p>
                    {money(challenge.saved_amount)} saved of {money(challenge.target_amount)} total
                    {challenge.current_week === 0 ? ' · Starts soon' : ` · Through week ${challenge.current_week}`}
                  </p>
                  <div className="bb-challenge-weeks">
                    {Array.from({ length: 52 }, (_, index) => {
                      const weekNumber = index + 1;
                      const saved = savedWeeks.get(weekNumber);
                      const available = !saved && weekNumber <= challenge.current_week;
                      const key = `${challenge.id}-${weekNumber}`;
                      return (
                        <div className={`bb-challenge-week${saved ? ' is-saved' : ''}`} key={weekNumber}>
                          <span>Week {weekNumber}</span>
                          <strong>{money(Number(challenge.starting_amount) * weekNumber)}</strong>
                          {saved ? (
                            <small>Saved {saved.contributed_on}</small>
                          ) : available ? (
                            <button
                              type="button"
                              disabled={busyWeek === key}
                              onClick={() => completeWeek(challenge, weekNumber)}
                            >
                              {busyWeek === key ? 'Saving…' : 'Mark saved'}
                            </button>
                          ) : (
                            <small>Upcoming</small>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>

      <h2>Active goals</h2>
      {active.length === 0 && <p>You don't have any active goals yet.</p>}
      {active.map((g) => {
        const hasChallenge = linkedGoalIds.has(g.id);
        return (
          <article key={g.id} className="card" style={{ marginBottom: 12 }}>
            <strong>{g.name}</strong>
            <div className="progress"><span style={{ width: `${g.percent}%` }} /></div>
            <small>
              {money(g.current_amount)} / {money(g.target_amount)} · {money(g.remaining_amount)} remaining
              {g.target_date && ` · Target ${g.target_date}`}
              {hasChallenge && ' · 52-week challenge linked'}
            </small>
            {!hasChallenge && (
              <>
                <div className="filters" style={{ marginTop: 12 }}>
                  <input
                    type="text" inputMode="decimal" autoComplete="off" placeholder="₹ 0.00"
                    pattern="[0-9]+(\.[0-9]{1,2})?" title="Enter an amount like 1500 or 1500.50"
                    value={amounts[g.id] || ''}
                    onChange={(e) => setAmounts({ ...amounts, [g.id]: e.target.value })}
                  />
                  <button onClick={() => contribute(g)}>Add savings</button>
                </div>
                <label>Tags (comma-separated)
                  <input
                    type="text"
                    placeholder="e.g. emergency, milestone"
                    value={tags[g.id] || ''}
                    onChange={(e) => setTags({ ...tags, [g.id]: e.target.value })}
                  />
                </label>
              </>
            )}
          </article>
        );
      })}

      {completed.length > 0 && (
        <>
          <h2>Completed goals</h2>
          {completed.map((g) => (
            <article key={g.id} className="card" style={{ marginBottom: 12 }}>
              <strong>✓ {g.name}</strong>
              <small>{money(g.current_amount)} / {money(g.target_amount)}</small>
            </article>
          ))}
        </>
      )}
    </>
  );
}
