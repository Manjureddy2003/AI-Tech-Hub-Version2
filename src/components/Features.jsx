import SectionHeader from './SectionHeader';
import { ChatbotIcon, ProjectsIcon, ResumeIcon, RoadmapIcon } from './Icons';
import { useAuth } from '../context/AuthContext';

const features = [
  {
    title: 'Resume Builder',
    description:
      'Create ATS-friendly resumes that help you get shortlisted by recruiters.',
    icon: ResumeIcon,
    href: '#resume-builder',
  },
  {
    title: 'AI Career Chatbot',
    description: 'Ask career questions and get AI-powered guidance.',
    icon: ChatbotIcon,
    href: '#ai-chatbot',
  },
  {
    title: 'Structured Learning Roadmaps',
    description: 'Step-by-step learning paths for different tech careers.',
    icon: RoadmapIcon,
    href: '#roadmaps',
  },
  {
    title: 'AI Products & Solutions',
    description: 'Explore AI products and solutions built to solve real user and business needs.',
    icon: ProjectsIcon,
    href: '#projects',
  },
];

function Features() {
  const { isAuthenticated, requireLogin } = useAuth();

  const handleFeatureClick = (event, feature) => {
    if (typeof window === 'undefined') return;

    if (!isAuthenticated) {
      event.preventDefault();
      requireLogin(`Please login to continue with ${feature.title}.`);
      return;
    }

    if (feature.href === '#resume-builder') {
      event.preventDefault();
      window.dispatchEvent(new CustomEvent('open-resume-builder'));
      window.history.replaceState(null, '', feature.href);
      document.querySelector(feature.href)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      return;
    }

    if (feature.href === '#ai-chatbot') {
      event.preventDefault();
      window.dispatchEvent(new CustomEvent('open-ai-chatbot'));
      window.history.replaceState(null, '', feature.href);
      document.querySelector('#product-highlights')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      return;
    }

    if (feature.href === '#roadmaps') {
      event.preventDefault();
      window.dispatchEvent(new CustomEvent('open-roadmaps-library', { detail: { query: 'AI Engineer roadmap' } }));
      window.history.replaceState(null, '', '#roadmaps');
      document.querySelector('#roadmaps')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      return;
    }

    if (feature.href === '#projects') {
      event.preventDefault();
      window.dispatchEvent(new CustomEvent('focus-ai-products-card'));
      window.history.replaceState(null, '', '#projects');
      document.querySelector('#projects')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      return;
    }

    if (feature.href.startsWith('#')) {
      event.preventDefault();
      window.history.replaceState(null, '', feature.href);
      document.querySelector(feature.href)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  };

  return (
    <section id="features" className="scroll-mt-28 py-24 sm:py-28">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <SectionHeader
          badge="Features"
          title="Everything You Need to Build a Tech Career"
          description="A clean, guided workflow that takes you from confusion to confidence with tools built specifically for students breaking into tech."
          center
        />

        <div className="mt-14 grid gap-6 md:grid-cols-2 xl:grid-cols-4">
          {features.map((feature) => {
            const Icon = feature.icon;

            return (
              <a
                key={feature.title}
                href={feature.href}
                onClick={(event) => handleFeatureClick(event, feature)}
                className="group rounded-[28px] border border-slate-200 bg-white p-7 shadow-lg shadow-slate-200/50 transition-all duration-300 hover:-translate-y-1.5 hover:border-blue-100 hover:shadow-xl hover:shadow-blue-100/60"
              >
                <div className="inline-flex rounded-2xl bg-blue-50 p-3 text-blue-700 transition-transform duration-300 group-hover:scale-105 group-hover:bg-blue-100">
                  <Icon className="h-6 w-6" />
                </div>
                <h3 className="mt-6 text-xl font-bold tracking-tight text-slate-900">
                  {feature.title}
                </h3>
                <p className="mt-3 text-base leading-7 text-slate-600">
                  {feature.description}
                </p>
              </a>
            );
          })}
        </div>
      </div>
    </section>
  );
}

export default Features;
