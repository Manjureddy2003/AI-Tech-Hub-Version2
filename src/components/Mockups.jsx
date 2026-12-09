import { useEffect, useState } from 'react';

function WindowFrame({ label, className = '', children }) {
  return (
    <div className={`overflow-hidden rounded-[24px] border border-slate-200 bg-white shadow-xl shadow-slate-200/70 ${className}`}>
      <div className="flex items-center justify-between border-b border-slate-100 bg-slate-50/90 px-4 py-3">
        <div className="flex items-center gap-2">
          <span className="h-2.5 w-2.5 rounded-full bg-rose-400" />
          <span className="h-2.5 w-2.5 rounded-full bg-amber-400" />
          <span className="h-2.5 w-2.5 rounded-full bg-emerald-400" />
        </div>
        <span className="rounded-full bg-white px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.2em] text-slate-500 shadow-sm">
          {label}
        </span>
      </div>
      {children}
    </div>
  );
}

function AnimatedLine({ className = '', delayClass = '' }) {
  return (
    <div className={`overflow-hidden rounded-full bg-slate-200 ${className}`}>
      <div className={`hero-demo-shimmer h-full rounded-full bg-[linear-gradient(90deg,rgba(191,219,254,0.15),rgba(148,163,184,0.45),rgba(191,219,254,0.15))] ${delayClass}`} />
    </div>
  );
}

function AnimatedTyping({ text, className = '', delayStyle = {} }) {
  return (
    <div className={`relative overflow-hidden whitespace-nowrap ${className}`} style={delayStyle}>
      <span className="hero-demo-typing inline-block">{text}</span>
      <span className="hero-demo-caret ml-1 inline-block h-[1em] w-[2px] bg-current align-[-0.12em]" />
    </div>
  );
}

export function ResumePreview({ compact = false }) {
  const demoProfiles = [
    {
      name: 'Manjunath Reddy',
      title: 'AI Engineer',
      email: 'manjunath@email.com',
      progress: 72,
      status: 'Filling Details',
      actions: ['Profile Scan', 'Skill Match', 'Save Draft'],
    },
    {
      name: 'Priya Sharma',
      title: 'Frontend Developer',
      email: 'priya@email.com',
      progress: 86,
      status: 'AI Optimizing',
      actions: ['ATS Scan', 'Auto Format', 'Rewrite Bullets'],
    },
    {
      name: 'Rahul Verma',
      title: 'Data Analyst',
      email: 'rahul@email.com',
      progress: 96,
      status: 'Resume Ready',
      actions: ['Export PDF', 'DOCX Ready', 'Share Link'],
    },
  ];

  const [frame, setFrame] = useState(0);

  useEffect(() => {
    const interval = window.setInterval(() => {
      setFrame((current) => current + 1);
    }, 90);

    return () => window.clearInterval(interval);
  }, []);

  const framesPerProfile = 120;
  const profileIndex = Math.floor(frame / framesPerProfile) % demoProfiles.length;
  const profileFrame = frame % framesPerProfile;
  const activeProfile = demoProfiles[profileIndex];

  const fillFrames = 34;
  const optimizeStartFrame = 38;
  const progressFrames = 48;

  const visibleNameLength =
    profileFrame <= fillFrames
      ? Math.floor((profileFrame / fillFrames) * activeProfile.name.length)
      : activeProfile.name.length;

  const visibleTitleLength =
    profileFrame <= fillFrames
      ? Math.floor((Math.max(profileFrame - 8, 0) / fillFrames) * activeProfile.title.length)
      : activeProfile.title.length;

  const visibleEmailLength =
    profileFrame <= fillFrames
      ? Math.floor((Math.max(profileFrame - 16, 0) / fillFrames) * activeProfile.email.length)
      : activeProfile.email.length;

  const animatedProgress =
    profileFrame < optimizeStartFrame
      ? 24
      : Math.floor(
          24 +
            (Math.min(profileFrame - optimizeStartFrame, progressFrames) / progressFrames) *
              (activeProfile.progress - 24),
        );

  const isGenerating = profileFrame >= optimizeStartFrame && profileFrame < optimizeStartFrame + progressFrames;
  const typedName = activeProfile.name.slice(0, visibleNameLength);
  const typedTitle = activeProfile.title.slice(0, visibleTitleLength);
  const typedEmail = activeProfile.email.slice(0, visibleEmailLength);

  return (
    <WindowFrame label="Resume Builder" className={compact ? 'max-w-[320px]' : ''}>
      <div className={`grid gap-4 ${compact ? 'grid-cols-[56px_1fr]' : 'grid-cols-[72px_1fr_132px]'} p-4`}>
        <div className="space-y-3 rounded-2xl bg-gradient-to-b from-slate-50 to-slate-100 p-3">
          {['Profile', 'Summary', 'Work', 'Skills'].map((label, index) => (
            <div
              key={label}
              className={`hero-demo-float flex items-center justify-center rounded-2xl border border-white/70 bg-white text-[9px] font-semibold uppercase tracking-[0.18em] text-slate-400 shadow-sm ${index === 0 ? 'h-10' : 'h-8'}`}
              style={{ animationDelay: `${index * 180}ms` }}
            >
              {!compact || index === 0 ? label.slice(0, compact ? 1 : label.length) : ''}
            </div>
          ))}
        </div>

        <div className="hero-demo-panel space-y-4 rounded-2xl border border-slate-100 bg-white p-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.18em] text-slate-400">Candidate</p>
              <div className={`hero-demo-float mt-2 h-3 rounded-full bg-slate-900 ${compact ? 'w-28' : 'w-36'}`} />
              <AnimatedLine className={`mt-2 h-2.5 ${compact ? 'w-24' : 'w-28'}`} />
            </div>
            <span className="hero-demo-pulse rounded-full bg-blue-50 px-3 py-1 text-[10px] font-semibold uppercase tracking-[0.18em] text-blue-700 shadow-sm">
              ATS Ready
            </span>
          </div>

          <div className="rounded-2xl border border-slate-100 bg-slate-50/80 p-3">
            <div className="flex items-center justify-between gap-3">
              <div className="h-2.5 w-16 rounded-full bg-slate-300" />
              <span className="rounded-full bg-white px-2.5 py-1 text-[10px] font-semibold text-emerald-600 shadow-sm">
                {activeProfile.status}
              </span>
            </div>
            <div className="mt-3 grid gap-2">
              {[
                { label: 'Full Name', value: typedName, caret: profileFrame <= fillFrames },
                { label: 'Professional Title', value: typedTitle, caret: profileFrame > 6 && profileFrame <= fillFrames + 8 },
                { label: 'Email Address', value: typedEmail, caret: profileFrame > 14 && profileFrame <= fillFrames + 16 },
              ].map((field, index) => (
                <div
                  key={field.label}
                  className="hero-demo-float rounded-xl bg-white px-3 py-2 shadow-sm"
                  style={{ animationDelay: `${index * 200}ms` }}
                >
                  <div className="text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-400">{field.label}</div>
                  <div className="mt-1 h-5 overflow-hidden text-[10px] font-semibold text-slate-500">
                    <span>{field.value || ' '}</span>
                    {field.caret ? <span className="hero-demo-caret ml-1 inline-block h-[1em] w-[2px] bg-slate-400 align-[-0.12em]" /> : null}
                  </div>
                  <AnimatedLine className={`mt-1 h-2.5 ${index === 0 ? 'w-5/6' : index === 1 ? 'w-2/3' : 'w-3/4'}`} delayClass={index === 1 ? 'hero-demo-delay-2' : index === 2 ? 'hero-demo-delay-3' : ''} />
                </div>
              ))}
            </div>
          </div>

          <div className={`grid gap-3 ${compact ? '' : 'sm:grid-cols-2'}`}>
            <div className="rounded-2xl bg-slate-50 p-3">
              <div className="flex items-center justify-between">
                <div className="h-2.5 w-20 rounded-full bg-slate-300" />
                <span className="text-[10px] font-semibold uppercase tracking-[0.14em] text-blue-600">Experience</span>
              </div>
              <div className="mt-3 space-y-2.5">
                <AnimatedLine className="h-2 w-full" />
                <AnimatedLine className="h-2 w-5/6" delayClass="hero-demo-delay-2" />
                <AnimatedLine className="h-2 w-4/5" delayClass="hero-demo-delay-3" />
              </div>
            </div>
            <div className="rounded-2xl bg-slate-50 p-3">
              <div className="flex items-center justify-between">
                <div className="h-2.5 w-14 rounded-full bg-slate-300" />
                <span className="text-[10px] font-semibold uppercase tracking-[0.14em] text-violet-600">Skills</span>
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                {['React', 'SQL', 'Python', compact ? null : 'FastAPI'].filter(Boolean).map((skill) => (
                  <span
                    key={skill}
                    className="hero-demo-float rounded-full bg-white px-2.5 py-1 text-[10px] font-semibold text-slate-500 shadow-sm"
                    style={{ animationDelay: `${skill.length * 40}ms` }}
                  >
                    {skill}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </div>

        {!compact ? (
          <div className="space-y-4 rounded-2xl bg-gradient-to-b from-slate-50 to-slate-100 p-4">
            <div>
              <div className="flex items-center justify-between">
                <div className="h-2.5 w-16 rounded-full bg-slate-300" />
                <span className="hero-demo-pulse text-xs font-semibold text-emerald-600">{animatedProgress}%</span>
              </div>
              <div className="mt-3 h-2 rounded-full bg-slate-200">
                <div
                  className={`h-2 rounded-full bg-gradient-to-r from-blue-500 to-violet-500 ${isGenerating ? 'hero-demo-progress-live' : 'hero-demo-progress'}`}
                  style={{ width: `${animatedProgress}%` }}
                />
              </div>
            </div>
            <div className="rounded-2xl bg-white p-3 shadow-sm">
              <div className="flex items-center justify-between">
                <div className="h-2.5 w-20 rounded-full bg-slate-300" />
                <span className="text-[10px] font-semibold uppercase tracking-[0.14em] text-violet-600">
                  {isGenerating ? 'Generating' : 'Completed'}
                </span>
              </div>
              <div className="mt-3 space-y-2">
                <AnimatedLine className="h-2 w-full" />
                <AnimatedLine className="h-2 w-11/12" delayClass="hero-demo-delay-2" />
                <AnimatedLine className="h-2 w-4/5" delayClass="hero-demo-delay-3" />
              </div>
            </div>
            <div className="rounded-2xl border border-blue-100 bg-blue-50/80 px-3 py-3 shadow-sm">
              <div className="text-[10px] font-semibold uppercase tracking-[0.16em] text-blue-700">Live Actions</div>
              <div className="mt-3 flex flex-wrap gap-2">
                {activeProfile.actions.map((action) => (
                  <span
                    key={action}
                    className="hero-demo-float rounded-full bg-white px-2.5 py-1 text-[10px] font-semibold text-blue-700 shadow-sm"
                  >
                    {action}
                  </span>
                ))}
              </div>
            </div>
          </div>
        ) : null}
      </div>
    </WindowFrame>
  );
}

export function ChatPreview({ compact = false }) {
  const demoChats = [
    {
      question: 'How do I start learning Python as a beginner?',
      answer:
        'Start with variables, conditions, loops, and functions. Then solve small problems and build one mini project.',
    },
    {
      question: 'Can you explain SQL joins in simple words?',
      answer:
        'Use joins to combine rows from tables. Start with INNER JOIN, then learn LEFT JOIN with one small example.',
    },
    {
      question: 'How can I improve my resume for tech roles?',
      answer:
        'Highlight projects, tools, measurable impact, and role-specific skills. Keep your resume clear, ATS-friendly, and concise.',
    },
  ];

  const [frame, setFrame] = useState(0);

  useEffect(() => {
    const interval = window.setInterval(() => {
      setFrame((current) => current + 1);
    }, 90);

    return () => window.clearInterval(interval);
  }, []);

  const framesPerConversation = 120;
  const conversationIndex = Math.floor(frame / framesPerConversation) % demoChats.length;
  const conversationFrame = frame % framesPerConversation;
  const activeConversation = demoChats[conversationIndex];

  const questionTypingFrames = 28;
  const answerStartFrame = 40;
  const answerTypingFrames = 44;

  const visibleQuestionLength =
    conversationFrame <= questionTypingFrames
      ? Math.floor((conversationFrame / questionTypingFrames) * activeConversation.question.length)
      : activeConversation.question.length;

  const visibleAnswerLength =
    conversationFrame < answerStartFrame
      ? 0
      : Math.floor(
          (Math.min(conversationFrame - answerStartFrame, answerTypingFrames) / answerTypingFrames) *
            activeConversation.answer.length,
        );

  const visibleQuestion = activeConversation.question.slice(0, visibleQuestionLength);
  const visibleAnswer = activeConversation.answer.slice(0, visibleAnswerLength);
  const showThinking = conversationFrame >= questionTypingFrames && conversationFrame < answerStartFrame;

  return (
    <WindowFrame label="AI Career Chatbot" className={`${compact ? 'max-w-[320px]' : ''} hero-demo-float`} >
      <div className={`hero-demo-chat-stream space-y-3 ${compact ? 'p-4' : 'p-5'}`}>
        <div className="flex items-start gap-2.5">
          <div className="hero-demo-pulse mt-1 h-8 w-8 rounded-full bg-gradient-to-br from-sky-400 to-blue-600" />
          <div className="hero-demo-float max-w-[80%] rounded-2xl rounded-tl-sm bg-slate-100 px-4 py-3 text-sm text-slate-600">
            Based on your target role, focus on SQL, dashboards, and 2 portfolio case studies.
          </div>
        </div>
        <div className="flex justify-end">
          <div className="hero-demo-chat-bubble max-w-[80%] rounded-2xl rounded-tr-sm bg-gradient-to-r from-blue-600 to-violet-600 px-4 py-3 text-sm text-white shadow-lg shadow-blue-200/70">
            <span>{visibleQuestion || ' '}</span>
            {conversationFrame <= questionTypingFrames ? <span className="hero-demo-caret ml-1 inline-block h-[1em] w-[2px] bg-white align-[-0.12em]" /> : null}
          </div>
        </div>
        <div className="flex items-start gap-2.5">
          <div className="hero-demo-pulse mt-1 h-8 w-8 rounded-full bg-gradient-to-br from-sky-400 to-blue-600" style={{ animationDelay: '240ms' }} />
          <div className="hero-demo-float max-w-[82%] rounded-2xl rounded-tl-sm bg-slate-100 px-4 py-3 text-sm text-slate-600" style={{ animationDelay: '180ms' }}>
            {showThinking ? (
              <div className="flex items-center gap-1.5 py-2">
                <span className="h-2 w-2 rounded-full bg-sky-400 hero-demo-dot" />
                <span className="h-2 w-2 rounded-full bg-blue-500 hero-demo-dot hero-demo-delay-2" />
                <span className="h-2 w-2 rounded-full bg-indigo-500 hero-demo-dot hero-demo-delay-3" />
              </div>
            ) : (
              <>
                <span>{visibleAnswer || ' '}</span>
                {conversationFrame >= answerStartFrame && conversationFrame <= answerStartFrame + answerTypingFrames ? (
                  <span className="hero-demo-caret ml-1 inline-block h-[1em] w-[2px] bg-slate-500 align-[-0.12em]" />
                ) : null}
              </>
            )}
          </div>
        </div>
        {!compact ? (
          <div className="rounded-2xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
            <div className="flex items-center justify-between gap-3">
              <div className="h-2.5 w-40 rounded-full bg-slate-200" />
              <div className="h-8 w-8 rounded-full bg-blue-600" />
            </div>
          </div>
        ) : null}
      </div>
    </WindowFrame>
  );
}

export function HeroPreview() {
  return (
    <div className="relative mx-auto max-w-[580px]">
      <div className="hero-demo-pulse absolute -left-10 top-10 h-32 w-32 rounded-full bg-sky-200/70 blur-3xl" />
      <div className="hero-demo-pulse absolute -right-6 bottom-2 h-36 w-36 rounded-full bg-violet-200/70 blur-3xl" style={{ animationDelay: '300ms' }} />
      <div className="hero-demo-shell relative rounded-[32px] border border-white/70 bg-white/80 p-3 shadow-[0_30px_70px_rgba(15,23,42,0.12)] backdrop-blur">
        <ResumePreview />
      </div>
      <div className="hero-demo-float absolute -bottom-8 right-0 hidden w-[48%] lg:block" style={{ animationDelay: '220ms' }}>
        <div className="rounded-[28px] border border-white/70 bg-white/90 p-3 shadow-[0_24px_50px_rgba(37,99,235,0.18)] backdrop-blur">
          <ChatPreview compact />
        </div>
      </div>
    </div>
  );
}
