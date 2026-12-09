import { useEffect, useState } from 'react';
import SectionHeader from './SectionHeader';
import {
  StepJobIcon,
  StepProjectsIcon,
  StepResumeIcon,
  StepRoadmapIcon,
} from './Icons';

const steps = [
  {
    title: 'Learn AI Fundamentals',
    description: 'Follow structured roadmaps to build strong foundations in AI and industry-relevant skills.',
    icon: StepRoadmapIcon,
  },
  {
    title: 'Solve Real-World Problems',
    description: 'Work on real problem statements and understand how AI can be applied to practical use cases.',
    icon: StepProjectsIcon,
  },
  {
    title: 'Build AI Solutions',
    description: 'Develop AI-powered solutions and projects that demonstrate real impact and value.',
    icon: StepResumeIcon,
  },
  {
    title: 'Grow Career & Monetize',
    description: 'Use your skills, projects, and AI solutions to land opportunities or earn by building products.',
    icon: StepJobIcon,
  },
];

function HowItWorks() {
  const [activeStep, setActiveStep] = useState(0);

  useEffect(() => {
    const focusAiProductsCard = () => {
      setActiveStep(2);
    };

    window.addEventListener('focus-ai-products-card', focusAiProductsCard);

    return () => {
      window.removeEventListener('focus-ai-products-card', focusAiProductsCard);
    };
  }, []);

  return (
    <section id="projects" className="scroll-mt-28 py-24 sm:py-28">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <SectionHeader
          badge="How It Works"
          title="How It Works: From Learning to Real AI Solutions"
          description="A step-by-step journey to learn AI, solve real-world problems, build solutions, and grow your career."
          center
        />

        <div className="relative mt-14">
          <div className="absolute left-1/2 top-[58px] hidden h-px w-[78%] -translate-x-1/2 bg-gradient-to-r from-transparent via-blue-200 to-transparent lg:block" />
          <div className="grid gap-6 md:grid-cols-2 xl:grid-cols-4">
            {steps.map((step, index) => {
              const Icon = step.icon;

              return (
                <article
                  key={step.title}
                  className={`relative rounded-[28px] border p-6 shadow-lg transition-all duration-300 hover:-translate-y-1 ${
                    activeStep === index
                      ? 'border-blue-200 bg-[linear-gradient(180deg,rgba(239,246,255,0.95),rgba(255,255,255,1))] shadow-xl shadow-blue-100/80 ring-2 ring-blue-100'
                      : 'border-slate-200 bg-white shadow-slate-200/50 hover:border-blue-100 hover:shadow-xl hover:shadow-blue-100/60'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <div className={`inline-flex rounded-2xl p-3 ${
                      activeStep === index ? 'bg-blue-100 text-blue-700' : 'bg-blue-50 text-blue-700'
                    }`}>
                      <Icon className="h-6 w-6" />
                    </div>
                    <span className={`text-sm font-bold ${
                      activeStep === index ? 'text-blue-300' : 'text-slate-300'
                    }`}>0{index + 1}</span>
                  </div>
                  <h3 className="mt-6 text-xl font-bold tracking-tight text-slate-900">
                    {step.title}
                  </h3>
                  <p className="mt-3 text-base leading-7 text-slate-600">
                    {step.description}
                  </p>
                  {activeStep === index ? (
                    <div className="mt-5 inline-flex items-center rounded-full border border-blue-100 bg-blue-50 px-3 py-1 text-xs font-semibold uppercase tracking-[0.18em] text-blue-700">
                      Selected
                    </div>
                  ) : null}
                </article>
              );
            })}
          </div>
        </div>
      </div>
    </section>
  );
}

export default HowItWorks;
