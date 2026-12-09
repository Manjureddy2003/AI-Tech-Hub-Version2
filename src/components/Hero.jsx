import { PrimaryButton, SecondaryButton } from './Buttons';
import { CheckCircleIcon, SparklesIcon } from './Icons';
import { HeroPreview } from './Mockups';
import { useAuth } from '../context/AuthContext';

const quickPoints = [
  {
    title: 'AI Roadmaps',
    description: 'Step-by-step guidance to learn AI and build your career',
  },
  {
    title: 'Resume & Interview AI Tools',
    description: 'Build strong resumes and prepare with AI-driven insights',
  },
  {
    title: 'AI Solutions & Projects',
    description: 'Work on real-world problems and build AI-powered solutions',
  },
];

function Hero() {
  const { isAuthenticated, requireLogin } = useAuth();

  const guardProtectedClick = (label) => (event) => {
    if (isAuthenticated) return;
    event.preventDefault();
    requireLogin(`Please login to continue with ${label}.`);
  };

  return (
    <section id="home" className="relative scroll-mt-28 overflow-hidden">
      <div className="absolute inset-x-0 top-0 -z-10 h-[560px] bg-[radial-gradient(circle_at_top_left,rgba(56,189,248,0.18),transparent_38%),radial-gradient(circle_at_top_right,rgba(124,58,237,0.16),transparent_34%),linear-gradient(180deg,#ffffff_0%,#f8fafc_100%)]" />
      <div className="mx-auto grid max-w-7xl gap-14 px-4 pb-24 pt-16 sm:px-6 lg:grid-cols-[1.05fr_0.95fr] lg:px-8 lg:pb-28 lg:pt-24">
        <div className="max-w-2xl">
          <div className="inline-flex items-center gap-2 rounded-full border border-blue-100 bg-white/90 px-4 py-2 text-sm font-semibold text-blue-700 shadow-sm shadow-blue-100/70">
            <SparklesIcon className="h-4 w-4" />
            AI-powered solutions & career growth platform
          </div>

          <h1 className="mt-8 text-4xl font-extrabold leading-tight tracking-tight text-slate-900 sm:text-5xl lg:text-6xl">
            Build AI Solutions & Grow Your Career
          </h1>

          <p className="mt-6 max-w-2xl text-lg leading-8 text-slate-600 sm:text-xl">
            Learn AI, solve real-world problems, build impactful solutions, and accelerate your
            career with practical tools and guidance.
          </p>

          <div className="mt-8 flex flex-col gap-4 sm:flex-row">
            <PrimaryButton href="#roadmaps" onClick={guardProtectedClick('Start Learning')}>Start Learning</PrimaryButton>
            <SecondaryButton href="#projects" icon onClick={guardProtectedClick('Explore AI Solutions')}>
              Explore AI Solutions
            </SecondaryButton>
          </div>

          <div className="mt-10 grid gap-3 sm:grid-cols-3">
            {quickPoints.map((point) => (
              <div
                key={point.title}
                className="flex items-start gap-3 rounded-2xl border border-white/80 bg-white/80 px-4 py-4 shadow-sm shadow-slate-200/70 backdrop-blur"
              >
                <div className="mt-0.5 rounded-full bg-emerald-50 p-1.5 text-emerald-600">
                  <CheckCircleIcon className="h-4 w-4" />
                </div>
                <div>
                  <p className="text-sm font-semibold leading-6 text-slate-900">{point.title}</p>
                  <p className="mt-1 text-sm leading-6 text-slate-600">{point.description}</p>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="relative flex items-center justify-center lg:justify-end">
          <HeroPreview />
        </div>
      </div>
    </section>
  );
}

export default Hero;
