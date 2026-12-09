import { useEffect, useState } from 'react';
import { PrimaryButton, SecondaryButton } from './Buttons';
import AICareerChatbotCard from './AICareerChatbotCard';
import ResumeBuilderSection from './ResumeBuilderSection';
import SectionHeader from './SectionHeader';
import { useAuth } from '../context/AuthContext';

const products = [
  {
    id: 'resume-product',
    title: 'Resume Builder',
    description: 'Structured resume creation with ATS optimization.',
    cta: 'Build Your Resume',
    href: '#resume-builder',
  },
];

function ExpandIcon({ expanded = false }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4">
      {expanded ? (
        <>
          <path d="M9 15H5v4" />
          <path d="M15 9h4V5" />
          <path d="M5 19l5-5" />
          <path d="M19 5l-5 5" />
        </>
      ) : (
        <>
          <path d="M15 3h6v6" />
          <path d="M9 21H3v-6" />
          <path d="M21 3l-7 7" />
          <path d="M3 21l7-7" />
        </>
      )}
    </svg>
  );
}

function ProductHighlight() {
  const { isAuthenticated } = useAuth();
  const [selectedProduct, setSelectedProduct] = useState('chatbot');
  const [showResumeBuilder, setShowResumeBuilder] = useState(false);
  const [resumeExpanded, setResumeExpanded] = useState(false);
  const [resumeBuilderResetKey, setResumeBuilderResetKey] = useState(0);

  useEffect(() => {
    const openResumeBuilder = () => {
      setSelectedProduct('resume');
      setShowResumeBuilder(true);
    };

    const openChatbot = () => {
      setSelectedProduct('chatbot');
      setShowResumeBuilder(false);
      setResumeExpanded(false);
    };

    window.addEventListener('open-resume-builder', openResumeBuilder);
    window.addEventListener('open-ai-chatbot', openChatbot);

    return () => {
      window.removeEventListener('open-resume-builder', openResumeBuilder);
      window.removeEventListener('open-ai-chatbot', openChatbot);
    };
  }, []);

  useEffect(() => {
    if (!resumeExpanded) return undefined;

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';

    const handleEscape = (event) => {
      if (event.key === 'Escape') {
        setResumeExpanded(false);
      }
    };

    window.addEventListener('keydown', handleEscape);

    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener('keydown', handleEscape);
    };
  }, [resumeExpanded]);

  useEffect(() => {
    if (isAuthenticated) return;
    setSelectedProduct('chatbot');
    setShowResumeBuilder(false);
    setResumeExpanded(false);
  }, [isAuthenticated]);

  return (
    <section id="product-highlights" className="py-24 sm:py-28">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <SectionHeader
          badge="Product Highlights"
          title="Product Highlight Section"
          description="Explore the core tools students use to build stronger resumes and get AI-powered career guidance."
          center
        />

        <div className="mt-14 grid gap-8 lg:grid-cols-1">
          {selectedProduct === 'resume'
            ? products.map((product, index) => (
            <div
              key={product.title}
              className={resumeExpanded ? 'fixed inset-0 z-50 overflow-y-auto bg-slate-950/50 p-4 backdrop-blur-sm sm:p-6' : ''}
            >
            <article
              id={index === 0 ? 'resume-builder' : product.id}
              className={
                resumeExpanded
                  ? 'mx-auto min-h-[calc(100vh-2rem)] w-full max-w-[1440px] overflow-hidden rounded-[32px] border border-slate-200 bg-[radial-gradient(circle_at_top_left,rgba(59,130,246,0.16),transparent_28%),radial-gradient(circle_at_top_right,rgba(14,165,233,0.14),transparent_28%),linear-gradient(180deg,#ffffff_0%,#f8fbff_52%,#f8fafc_100%)] shadow-2xl shadow-slate-950/30 sm:min-h-[calc(100vh-3rem)]'
                  : 'scroll-mt-28 overflow-hidden rounded-[32px] border border-slate-200 bg-white shadow-xl shadow-slate-200/60 transition-all duration-300 hover:-translate-y-1 hover:shadow-2xl hover:shadow-blue-100/60'
              }
            >
              {index === 0 && showResumeBuilder ? (
                <>
                  <div className="relative border-b border-slate-200/80 bg-[radial-gradient(circle_at_top_left,rgba(96,165,250,0.14),transparent_28%),linear-gradient(180deg,rgba(255,255,255,0.96),rgba(248,250,252,0.9))] px-5 py-5 sm:px-7">
                    <div className="absolute left-6 top-4 h-20 w-20 rounded-full bg-blue-200/40 blur-3xl" />
                    <div className="absolute right-8 top-0 h-24 w-24 rounded-full bg-cyan-200/40 blur-3xl" />
                    <div className="relative flex flex-col gap-4">
                      <div className="flex items-start justify-between gap-4">
                        <div className="inline-flex items-center gap-2 rounded-full border border-blue-100 bg-white/80 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.22em] text-blue-700 shadow-sm">
                          <span className="h-2 w-2 rounded-full bg-emerald-500" />
                          Live Resume Builder
                        </div>
                        <button
                          type="button"
                          onClick={() => setResumeExpanded((current) => !current)}
                          className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white/90 px-3 py-2 text-xs font-semibold text-slate-600 shadow-sm transition hover:-translate-y-0.5 hover:border-blue-200 hover:text-blue-700"
                          aria-label={resumeExpanded ? 'Minimize resume builder' : 'Expand resume builder'}
                          title={resumeExpanded ? 'Minimize resume builder' : 'Expand resume builder'}
                        >
                          <ExpandIcon expanded={resumeExpanded} />
                          <span>{resumeExpanded ? 'Minimize' : 'Expand'}</span>
                        </button>
                      </div>
                      <div className="flex flex-col gap-5 lg:flex-row lg:items-start lg:justify-between">
                        <div className="max-w-2xl">
                          <h3 className="text-2xl font-bold tracking-tight text-slate-900">Resume Builder</h3>
                          <p className="mt-3 text-base leading-7 text-slate-600">
                            Build a structured ATS-focused resume inside this card, then expand it when you want a larger workspace.
                          </p>
                        </div>
                        <div className="flex max-w-[440px] flex-wrap gap-3">
                          {['ATS Ready', 'DOCX + PDF', 'Fast Workflow'].map((item) => (
                            <div
                              key={item}
                              className="min-w-[110px] flex-1 rounded-2xl border border-white/70 bg-white/80 px-4 py-3 text-center text-xs font-semibold leading-5 text-slate-600 shadow-sm backdrop-blur sm:flex-none"
                            >
                              {item}
                            </div>
                          ))}
                        </div>
                      </div>
                      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                        <p className="text-sm font-medium text-slate-500">Press `Esc` anytime to minimize fullscreen mode.</p>
                        <div className="flex flex-col gap-3 sm:flex-row">
                          <button
                            type="button"
                            onClick={() => setResumeBuilderResetKey((current) => current + 1)}
                            className="inline-flex items-center justify-center rounded-full border border-slate-200 bg-white px-5 py-3 text-sm font-semibold text-slate-600 shadow-sm transition hover:-translate-y-0.5 hover:border-blue-200 hover:text-blue-700"
                          >
                            Reset Form
                          </button>
                          <SecondaryButton
                            onClick={() => {
                              setShowResumeBuilder(false);
                              setResumeExpanded(false);
                              setSelectedProduct('chatbot');
                            }}
                            fullWidth
                          >
                            Back to Chatbot
                          </SecondaryButton>
                        </div>
                      </div>
                    </div>
                  </div>
                  <div className={`bg-slate-50/70 ${resumeExpanded ? 'p-4 sm:p-7' : 'p-3 sm:p-6'}`}>
                    <ResumeBuilderSection key={resumeBuilderResetKey} embedded />
                  </div>
                </>
              ) : (
                <>
                  <div className="relative overflow-hidden bg-[radial-gradient(circle_at_top_left,rgba(96,165,250,0.16),transparent_28%),radial-gradient(circle_at_bottom_right,rgba(56,189,248,0.14),transparent_30%),linear-gradient(180deg,#eff6ff_0%,#ffffff_55%,#ffffff_100%)] p-7">
                    <div className="absolute -left-8 top-4 h-28 w-28 rounded-full bg-blue-200/40 blur-3xl" />
                    <div className="absolute right-0 top-0 h-32 w-32 rounded-full bg-cyan-200/40 blur-3xl" />
                    <div className="relative rounded-[28px] border border-white/60 bg-white/90 p-7 shadow-[inset_0_1px_0_rgba(255,255,255,0.65),0_20px_50px_rgba(59,130,246,0.10)]">
                      <div className="mx-auto flex max-w-md flex-col items-center text-center">
                        <div className="inline-flex items-center gap-2 rounded-full border border-blue-100 bg-blue-50/80 px-4 py-2 text-[11px] font-semibold uppercase tracking-[0.24em] text-blue-700 shadow-sm">
                          <span className="h-2 w-2 rounded-full bg-blue-600" />
                          Resume Builder
                        </div>
                        <h3 className="mt-6 text-3xl font-bold tracking-tight text-slate-900">
                          Open the live builder when you need it
                        </h3>
                        <p className="mt-4 text-base leading-7 text-slate-600">
                          Keep this section clean by default, then launch the full resume workflow only when the user clicks to build.
                        </p>
                        <div className="mt-8 grid w-full gap-3 sm:grid-cols-3">
                          {['ATS ready', 'PDF + DOCX', 'Custom sections'].map((item) => (
                            <div
                              key={item}
                              className="rounded-2xl border border-slate-200 bg-white px-4 py-4 text-sm font-semibold text-slate-600 shadow-sm"
                            >
                              {item}
                            </div>
                          ))}
                        </div>
                        <div className="mt-8 w-full rounded-[24px] border border-dashed border-blue-200 bg-blue-50/50 px-5 py-6 text-left">
                          <p className="text-sm font-semibold uppercase tracking-[0.2em] text-blue-700">
                            Closed by default
                          </p>
                          <p className="mt-3 text-sm leading-6 text-slate-600">
                            The full resume form appears only after the user clicks `Build Your Resume` or the `Resume Builder` feature card above.
                          </p>
                        </div>
                      </div>
                    </div>
                  </div>

                  <div className="px-7 pb-7">
                    <h3 className="text-2xl font-bold tracking-tight text-slate-900">
                      {product.title}
                    </h3>
                    <p className="mt-3 max-w-xl text-base leading-7 text-slate-600">
                      {product.description}
                    </p>
                    <div className="mt-6">
                      {index === 0 ? (
                        <PrimaryButton onClick={() => setShowResumeBuilder(true)}>{product.cta}</PrimaryButton>
                      ) : (
                        <SecondaryButton href={product.href} icon>
                          {product.cta}
                        </SecondaryButton>
                      )}
                    </div>
                  </div>
                </>
              )}
            </article>
            </div>
          ))
            : null}

          {selectedProduct === 'chatbot' ? <AICareerChatbotCard /> : null}
        </div>
      </div>
    </section>
  );
}

export default ProductHighlight;
