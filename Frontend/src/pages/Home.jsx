import { Link } from 'react-router-dom';

const features = [
  {
    icon: '↗',
    title: 'Know where it goes',
    description: 'Record income and expenses, organize transactions, and understand your spending patterns.',
  },
  {
    icon: '◎',
    title: 'Plan with purpose',
    description: 'Set practical monthly budgets and keep an eye on the categories that matter most.',
  },
  {
    icon: '✳',
    title: 'Make room to grow',
    description: 'Create savings goals, follow your progress, and turn small steps into steady habits.',
  },
];

export default function Home() {
  return (
    <main className="landing-page">
      <header className="landing-nav">
        <Link className="landing-brand" to="/" aria-label="BudgetBuddy home">
          <span className="landing-brand-mark">B</span>
          <span>budgetbuddy</span>
        </Link>
        <nav className="landing-nav-actions" aria-label="Main navigation">
          <Link className="landing-nav-login" to="/login">Log in</Link>
          <Link className="landing-nav-cta" to="/signup">Get started <span aria-hidden="true">→</span></Link>
        </nav>
      </header>

      <section className="landing-hero">
        <div className="landing-hero-copy">
          <span className="landing-eyebrow"><i /> A calmer way to manage money</span>
          <h1>Your money.<br />Your plan.<br /><em>Your progress.</em></h1>
          <p className="landing-intro">
            Bring your income, expenses, budgets, and savings goals together. Build a clearer picture of your finances, one thoughtful decision at a time.
          </p>
          <div className="landing-hero-actions">
            <Link className="landing-primary-btn" to="/signup">Create your free account <span aria-hidden="true">→</span></Link>
            <Link className="landing-text-link" to="/login">I already have an account</Link>
          </div>
          <div className="landing-trust-note"><span aria-hidden="true">✓</span> Simple to start · Built for everyday budgeting</div>
        </div>

        <div className="landing-visual" aria-label="Illustration of a personal finance overview">
          <div className="landing-orbit landing-orbit-one" />
          <div className="landing-orbit landing-orbit-two" />
          <div className="landing-float-tag landing-tag-top"><span>↗</span><div><strong>Stay on track</strong><small>One step at a time</small></div></div>
          <div className="landing-dashboard-card">
            <div className="landing-card-heading"><div><span className="landing-card-label">YOUR MONEY SNAPSHOT</span><strong>Monthly overview</strong></div><span className="landing-card-menu">•••</span></div>
            <div className="landing-balance-label">Your finances, at a glance</div>
            <div className="landing-balance">₹ 28,450</div>
            <div className="landing-balance-caption"><span /> Example overview · Not actual account data</div>
            <div className="landing-mini-stats">
              <div><span className="landing-stat-icon income-icon">↗</span><small>Income</small><strong>₹ 42,000</strong></div>
              <div><span className="landing-stat-icon expense-icon">↘</span><small>Expenses</small><strong>₹ 13,550</strong></div>
            </div>
            <div className="landing-chart-head"><strong>Spending rhythm</strong><span>Illustrative</span></div>
            <div className="landing-chart" aria-hidden="true">
              <i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i />
            </div>
            <div className="landing-chart-months"><span>W1</span><span>W2</span><span>W3</span><span>W4</span></div>
          </div>
          <div className="landing-float-tag landing-tag-bottom"><span>✳</span><div><strong>Goals in sight</strong><small>Keep your future in focus</small></div></div>
          <div className="landing-visual-caption">A little clarity can change how you spend.</div>
        </div>
      </section>

      <section className="landing-features" aria-labelledby="landing-features-title">
        <div className="landing-section-heading">
          <span className="landing-eyebrow">LESS GUESSWORK, MORE CLARITY</span>
          <h2 id="landing-features-title">Everything you need to feel<br /><em>good about your money.</em></h2>
          <p>Simple tools to help you stay aware, make a plan, and keep moving forward.</p>
        </div>
        <div className="landing-feature-grid">
          {features.map((feature) => (
            <article className="landing-feature-card" key={feature.title}>
              <span className="landing-feature-icon" aria-hidden="true">{feature.icon}</span>
              <h3>{feature.title}</h3>
              <p>{feature.description}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="landing-bottom-cta">
        <div><span className="landing-eyebrow">START WHERE YOU ARE</span><h2>Small steps. <em>Stronger habits.</em></h2><p>Give your finances a little more attention and a lot more direction.</p></div>
        <Link className="landing-primary-btn landing-bottom-btn" to="/signup">Get started with BudgetBuddy <span aria-hidden="true">→</span></Link>
      </section>

      <footer className="landing-footer">
        <Link className="landing-brand landing-footer-brand" to="/"><span className="landing-brand-mark">B</span><span>budgetbuddy</span></Link>
        <span>Spend with intention. Save with confidence.</span>
        <div><Link to="/login">Log in</Link><Link to="/signup">Sign up</Link></div>
      </footer>
    </main>
  );
}
