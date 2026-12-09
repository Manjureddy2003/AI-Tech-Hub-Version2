import { useEffect } from 'react';
import { AIProductsIcon, MentorIcon, ResumeIcon, RoadmapIcon, StepJobIcon, StepResumeIcon } from './Icons';
import './HubRedesign.css';

const featureCards = [
  {
    id: 'roadmaps',
    title: 'Roadmaps agent',
    description: 'Preview and download an expert route for any AI career target.',
    action: 'Open roadmaps',
    Icon: RoadmapIcon,
  },
  {
    id: 'mentor-agent',
    title: 'Mentor agent',
    description: 'A running conversation that adjusts your plan as your skills grow.',
    action: 'Talk to mentor',
    Icon: MentorIcon,
  },
  {
    id: 'resume',
    title: 'Resume builder',
    description: 'Import an old resume, fill the gaps, export an ATS-ready version.',
    action: 'Build resume',
    Icon: StepResumeIcon,
  },
  {
    id: 'products',
    title: 'AI products',
    description: 'Real-world problem statements and product-ready AI solutions.',
    action: 'View products',
    Icon: AIProductsIcon,
  },
  {
    id: 'job-agent',
    title: 'Job agent',
    description: 'Matched openings and application tracking, built on your roadmap.',
    action: 'Open job agent',
    Icon: StepJobIcon,
  },
];

function SystemOrbit() {
  return (
    <div className="hub-v6-orbit hub-v6-glass" aria-label="Connected AI Tech Hub tools">
      <span className="hub-v6-orbit-tag">SYSTEM MAP</span>
      <span className="hub-v6-orbit-status"><span />LIVE</span>
      <svg viewBox="0 0 400 400" role="img" aria-label="Career tools orbiting around you">
        <defs>
          <radialGradient id="hubCoreGrad" cx="35%" cy="30%" r="75%">
            <stop offset="0%" stopColor="#e877d9" />
            <stop offset="55%" stopColor="#9b7bff" />
            <stop offset="100%" stopColor="#4fe0d0" />
          </radialGradient>
          <filter id="hubGlow" x="-200%" y="-200%" width="500%" height="500%">
            <feGaussianBlur stdDeviation="6" result="blur" />
            <feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>
          <filter id="hubCoreGlow" x="-200%" y="-200%" width="500%" height="500%">
            <feGaussianBlur stdDeviation="14" result="blur" />
            <feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>
        </defs>
        <circle className="hub-v6-ring hub-v6-spin" cx="200" cy="200" r="150" />
        <circle className="hub-v6-ring hub-v6-spin-reverse" cx="200" cy="200" r="105" />
        <circle className="hub-v6-ring" cx="200" cy="200" r="60" strokeDasharray="2 5" />
        <circle cx="200" cy="200" r="42" fill="url(#hubCoreGrad)" filter="url(#hubCoreGlow)" opacity="0.55" />

        <g className="hub-v6-spin" filter="url(#hubGlow)">
          <circle cx="200" cy="50" r="10" fill="#9b7bff" />
          <text x="200" y="35" textAnchor="middle" className="hub-v6-node-label">ROADMAPS</text>
        </g>
        <g className="hub-v6-spin" filter="url(#hubGlow)">
          <circle cx="349" cy="240" r="10" fill="#4fe0d0" transform="rotate(120 200 200)" />
          <text x="349" y="225" textAnchor="middle" className="hub-v6-node-label" transform="rotate(120 200 200)">MENTOR</text>
        </g>
        <g className="hub-v6-spin" filter="url(#hubGlow)">
          <circle cx="83" cy="293" r="10" fill="#e877d9" transform="rotate(240 200 200)" />
          <text x="83" y="277" textAnchor="middle" className="hub-v6-node-label" transform="rotate(240 200 200)">RESUME</text>
        </g>

        <g className="hub-v6-spin-reverse" filter="url(#hubGlow)">
          <circle cx="200" cy="95" r="7" fill="#f4c15c" />
          <text x="200" y="82" textAnchor="middle" className="hub-v6-node-label">JOBS</text>
        </g>
        <g className="hub-v6-spin-reverse" filter="url(#hubGlow)">
          <circle cx="288" cy="258" r="7" fill="#9b7bff" transform="rotate(150 200 200)" />
          <text x="288" y="245" textAnchor="middle" className="hub-v6-node-label" transform="rotate(150 200 200)">PRODUCTS</text>
        </g>

        <circle cx="200" cy="200" r="34" fill="url(#hubCoreGrad)" />
        <text x="200" y="204" textAnchor="middle" className="hub-v6-core-label">YOU</text>
      </svg>
    </div>
  );
}

export function IsometricBackground() {
  return (
    <div className="hub-v6-iso-bg" aria-hidden="true">
      <div className="hub-v6-iso-scene">
        <div className="hub-v6-iso-tile hub-v6-iso-roadmaps">
          <div className="hub-v6-iso-face"><RoadmapIcon /><span>Roadmaps</span></div>
        </div>
        <div className="hub-v6-iso-tile hub-v6-iso-mentor">
          <div className="hub-v6-iso-face"><MentorIcon /><span>Mentor</span></div>
        </div>
        <div className="hub-v6-iso-tile hub-v6-iso-core">
          <div className="hub-v6-iso-face hub-v6-iso-hub"><strong>AI</strong><span>Career workspace</span></div>
        </div>
        <div className="hub-v6-iso-tile hub-v6-iso-resume">
          <div className="hub-v6-iso-face"><ResumeIcon /><span>Resume</span></div>
        </div>
        <div className="hub-v6-iso-tile hub-v6-iso-products">
          <div className="hub-v6-iso-face"><AIProductsIcon /><span>Products</span></div>
        </div>
        <div className="hub-v6-iso-tile hub-v6-iso-jobs">
          <div className="hub-v6-iso-face"><StepJobIcon /><span>Jobs</span></div>
        </div>
        <div className="hub-v6-iso-tile hub-v6-iso-progress">
          <div className="hub-v6-iso-face">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6"><path d="M4 12h16M4 6h16M4 18h10" /></svg>
            <span>Progress</span>
          </div>
        </div>
        <span className="hub-v6-iso-bar hub-v6-iso-bar-one" />
        <span className="hub-v6-iso-bar hub-v6-iso-bar-two" />
        <span className="hub-v6-iso-bar hub-v6-iso-bar-three" />
      </div>
    </div>
  );
}

export default function RedesignedHomePanel({ onSelect, isAuthenticated, openAuthModal }) {
  useEffect(() => {
    const elements = document.querySelectorAll('.hub-v6-reveal');
    if (!('IntersectionObserver' in window)) {
      elements.forEach((element) => element.classList.add('is-visible'));
      return undefined;
    }

    const observer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-visible');
          observer.unobserve(entry.target);
        }
      });
    }, { threshold: 0.15 });

    elements.forEach((element) => observer.observe(element));
    return () => observer.disconnect();
  }, []);

  return (
    <div className="hub-v6-home">
      <section className="hub-v6-hero">
        <div className="hub-v6-hero-copy">
          <div className="hub-v6-eyebrow"><span /> Workspace overview</div>
          <h1>Build your <span>AI career</span> from one console</h1>
          <p>
            Roadmaps, a mentor agent, an ATS-ready resume builder and job matching,
            working together as one system instead of five disconnected tools.
          </p>
          <div className="hub-v6-actions">
            <button type="button" className="hub-v6-button hub-v6-button-primary" onClick={() => onSelect('chatbot')}>
              Open AI chatbot <span aria-hidden="true">→</span>
            </button>
            <button type="button" className="hub-v6-button hub-v6-button-ghost" onClick={() => onSelect('roadmaps')}>
              Explore roadmaps
            </button>
            {!isAuthenticated ? (
              <button type="button" className="hub-v6-button hub-v6-button-ghost" onClick={() => openAuthModal('signup')}>
                Get started
              </button>
            ) : null}
          </div>
          <div className="hub-v6-readouts">
            <div><strong>5</strong><span>Connected tools</span></div>
            <div><strong>24/7</strong><span>Mentor uptime</span></div>
            <div><strong>Free</strong><span>To get started</span></div>
          </div>
        </div>
      </section>

      <section className="hub-v6-console hub-v6-glass hub-v6-reveal">
        <div className="hub-v6-console-side">
          <div>
            <span>Mentor console</span>
            <p>One continuous thread that adapts your roadmap as your skills change.</p>
          </div>
          <div className="hub-v6-live"><span />Responding</div>
        </div>
        <div className="hub-v6-console-chat">
          <div className="hub-v6-message hub-v6-message-ai"><b>AI</b><p>For a backend-leaning role, focus on Python, SQL and APIs, then ship two practical projects.</p></div>
          <div className="hub-v6-message hub-v6-message-user"><b>M</b><p>Can you create a beginner roadmap for Python and backend development?</p></div>
          <div className="hub-v6-message hub-v6-message-ai"><b>AI</b><div className="hub-v6-typing"><span /><span /><span /></div></div>
        </div>
      </section>

      <section className="hub-v6-features">
        <div className="hub-v6-section-label">The system</div>
        <h2>Five tools, one workspace</h2>
        <div className="hub-v6-feature-grid">
          {featureCards.map(({ id, title, description, action, Icon }) => (
            <button key={id} type="button" className="hub-v6-feature-card hub-v6-glass hub-v6-reveal" onClick={() => onSelect(id)}>
              <span className="hub-v6-feature-icon"><Icon /></span>
              <strong>{title}</strong>
              <p>{description}</p>
              <span className="hub-v6-feature-link">{action} →</span>
            </button>
          ))}
        </div>
      </section>

      <section className="hub-v6-about hub-v6-glass hub-v6-reveal">
        <div>
          <div className="hub-v6-section-label">About us</div>
          <h2>AI-powered careers and digital products, together in one platform.</h2>
          <p>AI Tech Hub brings AI-powered career tools and digital product development together in one platform. Create ATS-ready resumes, prepare for interviews, explore career opportunities, and build websites, AI applications, and automation solutions with confidence.</p>
        </div>
      </section>

      <footer className="hub-v6-footer">
        <span>AI Tech Hub</span>
      </footer>
    </div>
  );
}
