import { useEffect, useRef, useState } from 'react';
import { useAuth } from '../context/AuthContext';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');

const starterPrompts = [
  'I want to build an AI chatbot for my business',
  'Can you help me with resume screening automation?',
  'I need an AI solution for document processing',
  'I\'m looking for a custom AI workflow',
];

function parseMessageBlocks(text) {
  const parts = text.split(/```([\w+-]*)\n?([\s\S]*?)```/g);
  const blocks = [];

  for (let index = 0; index < parts.length; index += 3) {
    const plainText = parts[index];
    if (plainText?.trim()) {
      blocks.push({ type: 'text', content: plainText.trim() });
    }

    const language = parts[index + 1];
    const code = parts[index + 2];
    if (typeof code === 'string') {
      blocks.push({ type: 'code', language: language || 'code', content: code.trimEnd() });
    }
  }

  return blocks.length ? blocks : [{ type: 'text', content: text }];
}

function InlineMessageText({ text }) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, index) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={`strong-${index}`} className="font-semibold">{part.slice(2, -2)}</strong>;
    }
    return <span key={`text-${index}`}>{part}</span>;
  });
}

function MessageBubble({ role, content }) {
  const isUser = role === 'user';

  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
      <div className={`flex max-w-[88%] gap-3 ${isUser ? 'flex-row-reverse' : 'flex-row'}`}>
        <div
          className={`mt-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-xs font-bold shadow-lg ${
            isUser
              ? 'bg-gradient-to-br from-purple-500 to-pink-500 text-white shadow-purple-300/50'
              : 'bg-gradient-to-br from-emerald-400 via-teal-500 to-cyan-600 text-white shadow-green-200/50'
          }`}
        >
          {isUser ? 'U' : 'A'}
        </div>
        <div
          className={`rounded-[20px] px-4 py-3 text-sm leading-6 shadow-sm ${
            isUser
              ? 'rounded-tr-md bg-gradient-to-r from-purple-600 via-pink-500 to-rose-500 text-white shadow-purple-200/50'
              : 'rounded-tl-md border border-slate-600/50 bg-slate-900/70 text-slate-50 shadow-[0_15px_35px_rgba(2,6,23,0.30)] backdrop-blur'
          }`}
        >
          {parseMessageBlocks(content).map((block, index) =>
            block.type === 'code' ? (
              <div
                key={`${role}-code-${index}`}
                className="my-2 overflow-hidden rounded-lg border border-slate-700 bg-slate-950"
              >
                <div className="border-b border-slate-700 px-3 py-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  {block.language}
                </div>
                <pre className="overflow-x-auto px-4 py-2 text-xs leading-5 text-slate-200">
                  <code>{block.content}</code>
                </pre>
              </div>
            ) : (
              <div key={`${role}-text-${index}`} className="space-y-1">
                {block.content.split('\n').map((line, lineIndex) => (
                  line.trim() && <p key={`line-${lineIndex}`}><InlineMessageText text={line} /></p>
                ))}
              </div>
            )
          )}
        </div>
      </div>
    </div>
  );
}

function ExpandIcon({ expanded = false }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4">
      {expanded ? (
        <>
          <path d="M8 3H5a2 2 0 0 0-2 2v3m18 0V5a2 2 0 0 0-2-2h-3m0 18h3a2 2 0 0 0 2-2v-3M3 16v3a2 2 0 0 0 2 2h3" />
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

function SolutionConsultantChat() {
  const { isAuthenticated, openAuthModal, requireLogin, authorizedFetch } = useAuth();
  const [messages, setMessages] = useState([]);
  const [userInput, setUserInput] = useState('');
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState('');
  const [isExpanded, setIsExpanded] = useState(false);
  const [showProductsTable, setShowProductsTable] = useState(false);
  const [activeDemo, setActiveDemo] = useState(null);
  const [activeProductAgent, setActiveProductAgent] = useState(null);
  const [productAgentMessages, setProductAgentMessages] = useState([]);
  const [productAgentInput, setProductAgentInput] = useState('');
  const [productAgentSending, setProductAgentSending] = useState(false);
  const [productAgentError, setProductAgentError] = useState('');
  const [showSubmitButton, setShowSubmitButton] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitSuccess, setSubmitSuccess] = useState(false);
  const [submitError, setSubmitError] = useState('');
  const [contactName, setContactName] = useState('');
  const [contactEmail, setContactEmail] = useState('');
  const [contactPhone, setContactPhone] = useState('');
  const scrollAreaRef = useRef(null);
  const productAgentScrollRef = useRef(null);

  const sampleProducts = [
    {
      name: 'Resume Copilot Pro',
      overview: 'An AI resume assistant that helps users build ATS-ready resumes, optimize content, and generate polished career documents faster.',
      features: 'Resume parsing, ATS optimization, skill suggestions, guided editing, DOCX/PDF export',
      pricing: 'Free + Pro Plan',
      demoVideoLabel: 'Watch Demo',
      demoVideoUrl: 'https://drive.google.com/file/d/1x0dTRteln238ys2LW9HKb3pWSdA9uoB5/preview',
      agentSupport: 'Yes, guided resume agent',
      getStarted: 'Open Resume Builder',
    },
  ];

  useEffect(() => {
    if (!scrollAreaRef.current) return;
    scrollAreaRef.current.scrollTop = scrollAreaRef.current.scrollHeight;
  }, [messages, isSending]);

  useEffect(() => {
    if (!productAgentScrollRef.current) return;
    productAgentScrollRef.current.scrollTop = productAgentScrollRef.current.scrollHeight;
  }, [productAgentMessages, productAgentSending]);

  useEffect(() => {
    if (!activeProductAgent) return undefined;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const handleEscape = (event) => {
      if (event.key === 'Escape') setActiveProductAgent(null);
    };
    window.addEventListener('keydown', handleEscape);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener('keydown', handleEscape);
    };
  }, [activeProductAgent]);

  const openProductAgent = (product) => {
    if (!isAuthenticated) {
      requireLogin('Please login to chat with the Product AI Agent.');
      return;
    }
    setActiveProductAgent(product);
    setProductAgentMessages([]);
    setProductAgentInput('');
    setProductAgentError('');
  };

  const sendProductAgentMessage = async (rawInput) => {
    if (!activeProductAgent) return;
    const trimmed = rawInput.trim();
    if (!trimmed || productAgentSending) return;
    if (!isAuthenticated) {
      requireLogin('Please login to chat with the Product AI Agent.');
      return;
    }
    setProductAgentError('');
    setProductAgentInput('');
    const updatedMessages = [...productAgentMessages, { role: 'user', content: trimmed }];
    setProductAgentMessages(updatedMessages);
    setProductAgentSending(true);
    try {
      const response = await authorizedFetch(`${API_BASE_URL}/api/v1/product-agent/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          product_name: activeProductAgent.name,
          product_overview: activeProductAgent.overview,
          product_features: activeProductAgent.features,
          product_pricing: activeProductAgent.pricing,
          messages: updatedMessages,
        }),
      });
      if (!response.ok) {
        if (response.status === 401) {
          requireLogin('Please login to continue.');
          throw new Error('Please log in to continue.');
        }
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.detail || 'Agent is unavailable. Please try again.');
      }
      const data = await response.json();
      setProductAgentMessages((current) => [...current, { role: 'assistant', content: data.answer }]);
    } catch (requestError) {
      setProductAgentError(requestError.message || 'Something went wrong. Please try again.');
      setProductAgentMessages((current) => current.slice(0, -1));
    } finally {
      setProductAgentSending(false);
    }
  };

  const handleProductAgentSubmit = (event) => {
    event.preventDefault();
    sendProductAgentMessage(productAgentInput);
  };

  useEffect(() => {
    if (!isExpanded) return undefined;

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';

    const handleEscape = (event) => {
      if (event.key === 'Escape') {
        setIsExpanded(false);
      }
    };

    window.addEventListener('keydown', handleEscape);

    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener('keydown', handleEscape);
    };
  }, [isExpanded]);

  const sendMessage = async (rawInput) => {
    const trimmed = rawInput.trim();
    if (!trimmed || isSending) return;
    
    if (!isAuthenticated) {
      setError('Please log in to use the Solution Consultant.');
      requireLogin('Please login to use the AI-driven Solution Consultant Agent.');
      return;
    }

    setError('');
    setUserInput('');
    
    // Add user message to chat
    const updatedMessages = [...messages, { role: 'user', content: trimmed }];
    setMessages(updatedMessages);
    setIsSending(true);

    try {
      const response = await authorizedFetch(`${API_BASE_URL}/api/v1/solution-consultant/chat`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ messages: updatedMessages }),
      });

      if (!response.ok) {
        if (response.status === 401) {
          requireLogin('Please login to continue with the Solution Consultant.');
          throw new Error('Please log in to continue.');
        }
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.detail || 'The Solution Consultant is unavailable. Please try again.');
      }

      const data = await response.json();
      setMessages((current) => [...current, { role: 'assistant', content: data.answer }]);
      // Show submit button when the agent confirms the team will contact the user
      const lower = (data.answer || '').toLowerCase();
      if (
        lower.includes('team will contact') ||
        lower.includes('contact you shortly') ||
        lower.includes('get back to you') ||
        lower.includes('process will start')
      ) {
        setShowSubmitButton(true);
      }
    } catch (requestError) {
      setError(requestError.message || 'Something went wrong. Please try again.');
      // Remove the user message if the request failed
      setMessages((current) => current.slice(0, -1));
    } finally {
      setIsSending(false);
    }
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    sendMessage(userInput);
  };

  const resetChat = () => {
    setMessages([]);
    setUserInput('');
    setError('');
    setIsSending(false);
    setShowSubmitButton(false);
    setSubmitSuccess(false);
    setSubmitError('');
    setContactName('');
    setContactEmail('');
    setContactPhone('');
  };

  const submitInquiry = async () => {
    if (!isAuthenticated) {
      requireLogin('Please login to submit your request.');
      return;
    }
    if (!contactName.trim() || !contactEmail.trim() || !contactPhone.trim()) {
      setSubmitError('Please fill in all contact fields before submitting.');
      return;
    }
    setIsSubmitting(true);
    setSubmitError('');
    try {
      const response = await authorizedFetch(`${API_BASE_URL}/api/v1/solution-consultant/submit`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          messages,
          contact_name: contactName.trim(),
          contact_email: contactEmail.trim(),
          contact_phone: contactPhone.trim(),
        }),
      });
      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.detail || 'Submission failed. Please try again.');
      }
      setSubmitSuccess(true);
    } catch (err) {
      setSubmitError(err.message || 'Submission failed. Please try again.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const wrapperClasses = isExpanded
    ? 'fixed inset-0 z-50 overflow-y-auto bg-slate-950/70 p-4 backdrop-blur-sm sm:p-6'
    : '';

  const articleClasses = isExpanded
    ? 'mx-auto min-h-[calc(100vh-2rem)] w-full max-w-[1400px] overflow-hidden rounded-2xl border border-slate-600/40 bg-gradient-to-br from-slate-900/95 via-slate-900/92 to-slate-950/90 shadow-2xl shadow-slate-950/50 sm:min-h-[calc(100vh-3rem)]'
    : 'scroll-mt-28 overflow-hidden rounded-2xl border border-slate-600/40 bg-gradient-to-br from-slate-900/95 via-slate-900/92 to-slate-950/90 shadow-xl shadow-slate-950/40';

  const hasConversation = messages.length > 0 || isSending;
  const chatPanelHeight = isExpanded
    ? 'h-[calc(100vh-20rem)] min-h-[400px]'
    : hasConversation
      ? 'h-[280px]'
      : 'min-h-[100px]';

  return (
    <div className={wrapperClasses}>
      <article id="solution-consultant" className={articleClasses}>
        <div className="relative border-b border-slate-700/50 px-6 pb-6 pt-7 sm:px-8">
          <div className="absolute -left-10 top-4 h-28 w-28 rounded-full bg-emerald-500/10 blur-3xl" />
          <div className="absolute right-0 top-0 h-32 w-32 rounded-full bg-cyan-500/10 blur-3xl" />
          
          <div className="relative">
            <div className="flex items-start justify-between gap-4">
              <div className="inline-flex items-center gap-2 rounded-full border border-emerald-400/30 bg-slate-950/60 px-3 py-1.5 text-[11px] font-semibold uppercase tracking-[0.22em] text-emerald-300 shadow-sm">
                <span className="h-2 w-2 rounded-full bg-emerald-500 animate-pulse" />
                AI Solution Consultant
              </div>
            </div>

            <div className="mt-4">
              <h3 className="text-2xl font-bold tracking-tight text-white">
                🚀 AI-Driven Solution Consultant
              </h3>
              <p className="mt-2 text-sm leading-6 text-slate-300">
                Tell us about your problem, and our AI consultant will understand your needs, suggest a tailored AI solution,
                and provide dynamic pricing—all in one conversation.
              </p>
              <div className="mt-4 flex justify-start">
                <button
                  type="button"
                  onClick={() => setShowProductsTable((current) => !current)}
                  className="inline-flex items-center justify-center rounded-full bg-gradient-to-r from-blue-600 to-violet-600 px-5 py-2.5 text-sm font-semibold text-white shadow-lg shadow-blue-900/30 transition hover:-translate-y-0.5 hover:shadow-xl"
                >
                  {showProductsTable ? 'Hide AI Products' : 'Show AI Products'}
                </button>
              </div>
            </div>
          </div>
        </div>

        <div className="p-5 sm:p-7 space-y-6">
          {showProductsTable ? (
            <div className="overflow-hidden rounded-2xl border border-slate-600/40 bg-slate-950/40 shadow-lg backdrop-blur">
              <div className="overflow-x-auto">
                <table className="min-w-[1100px] w-full border-collapse text-left">
                  <thead className="bg-slate-900/80">
                    <tr className="border-b border-slate-700/70">
                      <th className="border-r border-slate-700/70 px-5 py-4 text-base font-semibold text-white">AI Product Name</th>
                      <th className="border-r border-slate-700/70 px-5 py-4 text-base font-semibold text-white">Overview</th>
                      <th className="border-r border-slate-700/70 px-5 py-4 text-base font-semibold text-white">Key Features</th>
                      <th className="border-r border-slate-700/70 px-5 py-4 text-base font-semibold text-white">Pricing</th>
                      <th className="border-r border-slate-700/70 px-5 py-4 text-base font-semibold text-white">Demo Video</th>
                      <th className="border-r border-slate-700/70 px-5 py-4 text-base font-semibold text-white">AI Agent Support</th>
                      <th className="px-5 py-4 text-base font-semibold text-white">Get Started</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sampleProducts.map((product) => (
                      <tr key={product.name} className="border-b border-slate-800/80 align-top last:border-b-0">
                        <td className="border-r border-slate-800/80 px-5 py-5 text-sm font-semibold text-violet-200">{product.name}</td>
                        <td className="border-r border-slate-800/80 px-5 py-5 text-sm leading-7 text-slate-300">{product.overview}</td>
                        <td className="border-r border-slate-800/80 px-5 py-5 text-sm leading-7 text-slate-300">{product.features}</td>
                        <td className="border-r border-slate-800/80 px-5 py-5 text-sm text-slate-200">{product.pricing}</td>
                        <td className="border-r border-slate-800/80 px-5 py-5 text-sm">
                          <button
                            type="button"
                            onClick={() => setActiveDemo({ title: product.name, url: product.demoVideoUrl })}
                            className="font-semibold text-sky-200 transition hover:text-sky-100"
                          >
                            {product.demoVideoLabel}
                          </button>
                        </td>
                        <td className="border-r border-slate-800/80 px-5 py-5 text-sm">
                          <button
                            type="button"
                            onClick={() => openProductAgent(product)}
                            className="inline-flex items-center gap-2 rounded-none border border-emerald-400/30 bg-emerald-500/10 px-3 py-1.5 text-sm font-semibold text-emerald-300 transition hover:border-emerald-300/50 hover:bg-emerald-500/20 hover:text-emerald-100"
                            title={`Chat with the AI Agent for ${product.name}`}
                          >
                            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-4 w-4 shrink-0">
                              <path d="M12 2a2 2 0 0 1 2 2v1h3a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3V8a3 3 0 0 1 3-3h3V4a2 2 0 0 1 2-2z" />
                              <circle cx="9" cy="11" r="1" fill="currentColor" stroke="none" />
                              <circle cx="15" cy="11" r="1" fill="currentColor" stroke="none" />
                              <path d="M9 15s1 1.5 3 1.5 3-1.5 3-1.5" strokeLinecap="round" />
                              <path d="M8 5V3M16 5V3" strokeLinecap="round" />
                            </svg>
                            {product.agentSupport}
                          </button>
                        </td>
                        <td className="px-5 py-5">
                          <button
                            type="button"
                            className="inline-flex items-center justify-center rounded-full border border-violet-400/30 bg-violet-500/10 px-4 py-2 text-sm font-semibold text-violet-200 transition hover:border-violet-300/40 hover:bg-violet-500/15"
                          >
                            {product.getStarted}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : null}

          <div className="overflow-hidden rounded-2xl border border-slate-600/40 bg-slate-950/40 shadow-lg backdrop-blur">
            <div className="flex items-center justify-between border-b border-slate-700/50 bg-slate-950/50 px-4 py-3">
              <div className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full bg-emerald-400 animate-pulse" />
                <span className="h-2.5 w-2.5 rounded-full bg-cyan-400" />
                <span className="h-2.5 w-2.5 rounded-full bg-teal-400" />
              </div>
              <span className="rounded-full border border-slate-700 bg-slate-900/60 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.2em] text-slate-400 shadow-sm">
                Consultant Chat
              </span>
            </div>

            <div
              ref={scrollAreaRef}
              className={`${chatPanelHeight} space-y-4 overflow-y-auto bg-slate-900/20 px-4 py-5 sm:px-6`}
            >
              {messages.length === 0 && !isSending && (
                <div className="flex h-full items-center justify-center">
                  <div className="text-center">
                    <div className="mb-4 text-4xl">💡</div>
                    <p className="text-sm text-slate-400">
                      Start by telling us about your problem or business challenge.
                    </p>
                  </div>
                </div>
              )}

              {messages.map((message, index) => (
                <MessageBubble key={`${message.role}-${index}`} role={message.role} content={message.content} />
              ))}

              {isSending && (
                <div className="flex justify-start">
                  <div className="flex items-center gap-2 rounded-xl rounded-tl-md border border-slate-600/50 bg-slate-800/50 px-4 py-3 text-sm text-slate-300 shadow-sm">
                    <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-500" />
                    <span className="h-2 w-2 animate-pulse rounded-full bg-cyan-500 [animation-delay:100ms]" />
                    <span className="h-2 w-2 animate-pulse rounded-full bg-teal-500 [animation-delay:200ms]" />
                    <span className="ml-1 text-xs">Thinking...</span>
                  </div>
                </div>
              )}
            </div>

            <div className="border-t border-slate-700/50 bg-slate-950/30 p-4 sm:p-5">
              <form onSubmit={handleSubmit} className="space-y-3">
                {!isAuthenticated && (
                  <div className="rounded-lg border border-emerald-400/20 bg-emerald-500/5 px-4 py-3 text-sm leading-6 text-emerald-100">
                    Log in to start a consultation with our AI Solution Consultant.
                    <button
                      type="button"
                      onClick={() => requireLogin('Please login to use the Solution Consultant.')}
                      className="mt-3 inline-flex items-center justify-center rounded-lg border border-emerald-400/30 bg-slate-900/80 px-4 py-2 text-sm font-semibold text-emerald-200 transition hover:border-emerald-300/50 hover:bg-slate-900"
                    >
                      Login to Start
                    </button>
                  </div>
                )}

                {error && (
                  <div className="rounded-lg border border-red-400/20 bg-red-500/5 px-4 py-2 text-sm text-red-200">
                    {error}
                  </div>
                )}

                {messages.length === 0 && isAuthenticated && (
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {starterPrompts.map((prompt) => (
                      <button
                        key={prompt}
                        type="button"
                        onClick={() => sendMessage(prompt)}
                        disabled={isSending}
                        className="rounded-lg border border-slate-600/40 bg-slate-800/40 px-3 py-2 text-left text-xs text-slate-300 transition hover:border-emerald-400/30 hover:bg-slate-800/60 hover:text-slate-100 disabled:opacity-50"
                      >
                        {prompt}
                      </button>
                    ))}
                  </div>
                )}

                <div className="rounded-lg border border-slate-600/40 bg-slate-900/60 p-3 shadow-inner">
                  <textarea
                    rows={3}
                    value={userInput}
                    onChange={(event) => setUserInput(event.target.value)}
                    onKeyDown={(event) => {
                      if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                        event.preventDefault();
                        if (isAuthenticated && !isSending && userInput.trim()) {
                          event.currentTarget.form?.requestSubmit();
                        }
                      }
                    }}
                    placeholder="Describe your problem, business need, or AI solution idea..."
                    aria-label="Describe your requirement. Press Enter to send or Shift plus Enter for a new line."
                    disabled={!isAuthenticated || isSending}
                    className="w-full resize-none border-0 bg-transparent px-3 py-2 text-sm leading-6 text-slate-100 outline-none placeholder:text-slate-500 disabled:opacity-50"
                  />
                  <div className="mt-2 flex items-center justify-between gap-3 border-t border-slate-700/50 px-2 pt-3">
                    <span className="text-xs font-medium text-slate-400">
                      {isSending ? 'Consultant is thinking...' : 'Press Enter to send · Shift+Enter for a new line'}
                    </span>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={resetChat}
                        disabled={messages.length === 0 || isSending}
                        className="inline-flex items-center justify-center rounded-lg border border-slate-600 bg-slate-900/60 px-4 py-2.5 text-sm font-semibold text-slate-300 shadow-sm transition hover:-translate-y-0.5 hover:border-slate-500 hover:text-slate-100 disabled:opacity-50 disabled:hover:translate-y-0"
                      >
                        Reset
                      </button>
                      <button
                        type="submit"
                        disabled={!isAuthenticated || isSending || !userInput.trim()}
                        className="inline-flex items-center justify-center rounded-lg bg-gradient-to-r from-emerald-600 to-cyan-600 px-6 py-2.5 text-sm font-semibold text-white shadow-lg transition hover:-translate-y-0.5 hover:shadow-emerald-500/30 disabled:opacity-50 disabled:hover:translate-y-0"
                      >
                        {isSending ? 'Sending...' : 'Send'}
                      </button>
                    </div>
                  </div>
                </div>
              </form>

              {/* Submit inquiry CTA */}
              {showSubmitButton && (
                <div className="mt-4">
                  {submitSuccess ? (
                    <div className="flex items-start gap-3 rounded-xl border border-emerald-400/30 bg-emerald-500/10 px-5 py-4">
                      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-emerald-500/20 text-emerald-300">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-5 w-5">
                          <path d="M20 6L9 17l-5-5" strokeLinecap="round" strokeLinejoin="round" />
                        </svg>
                      </div>
                      <div>
                        <p className="text-sm font-semibold text-emerald-200">Request Submitted!</p>
                        <p className="mt-0.5 text-xs leading-5 text-emerald-300/80">
                          We have received your request. Our team will get back to you within <span className="font-semibold">24 hours</span>.
                        </p>
                      </div>
                    </div>
                  ) : (
                    <div className="flex flex-col gap-4 rounded-xl border border-violet-400/20 bg-violet-500/5 px-5 py-5">
                      <div>
                        <p className="text-sm font-semibold text-violet-200">Ready to get started?</p>
                        <p className="mt-0.5 text-xs text-slate-400">Fill in your contact details and our team will reach you within 24 hours.</p>
                      </div>
                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                        <div className="flex flex-col gap-1">
                          <label className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Full Name *</label>
                          <input
                            type="text"
                            value={contactName}
                            onChange={(e) => setContactName(e.target.value)}
                            placeholder="Your full name"
                            className="rounded-lg border border-slate-600/50 bg-slate-900/60 px-3 py-2 text-sm text-slate-100 outline-none placeholder:text-slate-500 focus:border-violet-400/50"
                          />
                        </div>
                        <div className="flex flex-col gap-1">
                          <label className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Email Address *</label>
                          <input
                            type="email"
                            value={contactEmail}
                            onChange={(e) => setContactEmail(e.target.value)}
                            placeholder="your@email.com"
                            className="rounded-lg border border-slate-600/50 bg-slate-900/60 px-3 py-2 text-sm text-slate-100 outline-none placeholder:text-slate-500 focus:border-violet-400/50"
                          />
                        </div>
                        <div className="flex flex-col gap-1">
                          <label className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Phone Number *</label>
                          <input
                            type="tel"
                            value={contactPhone}
                            onChange={(e) => setContactPhone(e.target.value)}
                            placeholder="+91 98765 43210"
                            className="rounded-lg border border-slate-600/50 bg-slate-900/60 px-3 py-2 text-sm text-slate-100 outline-none placeholder:text-slate-500 focus:border-violet-400/50"
                          />
                        </div>
                      </div>
                      <div className="flex items-center justify-between gap-3">
                        {submitError && (
                          <span className="text-xs text-red-300">{submitError}</span>
                        )}
                        <button
                          type="button"
                          onClick={submitInquiry}
                          disabled={isSubmitting}
                          className="ml-auto inline-flex items-center justify-center gap-2 rounded-lg bg-gradient-to-r from-violet-600 to-purple-600 px-5 py-2.5 text-sm font-semibold text-white shadow-lg shadow-violet-900/30 transition hover:-translate-y-0.5 hover:shadow-violet-500/30 disabled:opacity-60 disabled:hover:translate-y-0"
                        >
                          {isSubmitting ? (
                            <>
                              <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white/30 border-t-white" />
                              Submitting...
                            </>
                          ) : (
                            <>
                              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4">
                                <path d="M22 2L11 13" strokeLinecap="round" strokeLinejoin="round" />
                                <path d="M22 2L15 22l-4-9-9-4 20-7z" strokeLinecap="round" strokeLinejoin="round" />
                              </svg>
                              Submit Request to Team
                            </>
                          )}
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>

        {activeProductAgent ? (
          <div className="fixed inset-0 z-50 flex items-stretch bg-slate-950/98 backdrop-blur-sm">
            <div className="flex h-full w-full flex-col overflow-hidden">
              {/* Header */}
              <div className="flex items-center justify-between border-b border-slate-700/70 bg-slate-900/90 px-5 py-4 sm:px-7">
                <div className="flex items-center gap-3">
                  <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-emerald-400 via-teal-500 to-cyan-600 shadow-lg shadow-emerald-500/20">
                    <svg viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="1.8" className="h-5 w-5">
                      <path d="M12 2a2 2 0 0 1 2 2v1h3a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3V8a3 3 0 0 1 3-3h3V4a2 2 0 0 1 2-2z" />
                      <circle cx="9" cy="11" r="1" fill="white" stroke="none" />
                      <circle cx="15" cy="11" r="1" fill="white" stroke="none" />
                      <path d="M9 15s1 1.5 3 1.5 3-1.5 3-1.5" strokeLinecap="round" />
                      <path d="M8 5V3M16 5V3" strokeLinecap="round" />
                    </svg>
                  </div>
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-base font-bold text-white">{activeProductAgent.name} AI Agent</span>
                      <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/30 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-300">
                        <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />
                        Live
                      </span>
                    </div>
                    <p className="text-xs text-slate-400">Ask anything about {activeProductAgent.name}</p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => { setProductAgentMessages([]); setProductAgentInput(''); setProductAgentError(''); }}
                    disabled={productAgentMessages.length === 0 || productAgentSending}
                    className="inline-flex items-center justify-center rounded-lg border border-slate-700 bg-slate-800/60 px-3 py-2 text-xs font-semibold text-slate-300 transition hover:border-slate-500 hover:text-slate-100 disabled:opacity-40"
                  >
                    Clear
                  </button>
                  <button
                    type="button"
                    onClick={() => setActiveProductAgent(null)}
                    className="inline-flex items-center justify-center rounded-full border border-slate-700 bg-slate-800/60 p-2 text-slate-300 transition hover:border-slate-500 hover:text-white"
                    aria-label="Close agent"
                  >
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4">
                      <path d="M18 6L6 18M6 6l12 12" strokeLinecap="round" />
                    </svg>
                  </button>
                </div>
              </div>

              {/* Product context banner */}
              <div className="border-b border-slate-800/60 bg-slate-900/50 px-5 py-3 sm:px-7">
                <div className="flex flex-wrap gap-x-6 gap-y-1 text-xs text-slate-400">
                  <span><span className="font-semibold text-slate-300">Features:</span> {activeProductAgent.features}</span>
                  <span><span className="font-semibold text-slate-300">Pricing:</span> {activeProductAgent.pricing}</span>
                </div>
                <p className="mt-1 text-[11px] text-slate-500">Press Esc to close</p>
              </div>

              {/* Messages */}
              <div
                ref={productAgentScrollRef}
                className="flex-1 space-y-4 overflow-y-auto bg-slate-900/30 px-4 py-5 sm:px-8"
              >
                {productAgentMessages.length === 0 && !productAgentSending && (
                  <div className="flex h-full items-center justify-center">
                    <div className="text-center">
                      <div className="mb-4 text-5xl">🤖</div>
                      <p className="text-sm text-slate-400">Hi! I'm the AI Agent for <span className="font-semibold text-emerald-300">{activeProductAgent.name}</span>.</p>
                      <p className="mt-1 text-xs text-slate-500">Ask me anything about this product — features, pricing, how to get started, and more.</p>
                      <div className="mt-5 grid grid-cols-1 gap-2 sm:grid-cols-2 max-w-lg mx-auto">
                        {[
                          `What can ${activeProductAgent.name} do for me?`,
                          'How do I get started?',
                          `What is included in the pricing?`,
                          'What are the key features?',
                        ].map((prompt) => (
                          <button
                            key={prompt}
                            type="button"
                            onClick={() => sendProductAgentMessage(prompt)}
                            disabled={productAgentSending}
                            className="rounded-lg border border-slate-700/60 bg-slate-800/40 px-3 py-2 text-left text-xs text-slate-300 transition hover:border-emerald-400/30 hover:bg-slate-800/70 hover:text-slate-100 disabled:opacity-50"
                          >
                            {prompt}
                          </button>
                        ))}
                      </div>
                    </div>
                  </div>
                )}
                {productAgentMessages.map((msg, index) => (
                  <MessageBubble key={`pa-${msg.role}-${index}`} role={msg.role} content={msg.content} />
                ))}
                {productAgentSending && (
                  <div className="flex justify-start">
                    <div className="flex items-center gap-2 rounded-xl rounded-tl-md border border-slate-600/50 bg-slate-800/50 px-4 py-3 text-sm text-slate-300 shadow-sm">
                      <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-500" />
                      <span className="h-2 w-2 animate-pulse rounded-full bg-cyan-500 [animation-delay:100ms]" />
                      <span className="h-2 w-2 animate-pulse rounded-full bg-teal-500 [animation-delay:200ms]" />
                      <span className="ml-1 text-xs">Agent is thinking...</span>
                    </div>
                  </div>
                )}
              </div>

              {/* Input */}
              <div className="border-t border-slate-700/50 bg-slate-950/60 p-4 sm:p-5">
                {productAgentError && (
                  <div className="mb-3 rounded-lg border border-red-400/20 bg-red-500/5 px-4 py-2 text-sm text-red-200">
                    {productAgentError}
                  </div>
                )}
                <form onSubmit={handleProductAgentSubmit}>
                  <div className="rounded-lg border border-slate-600/40 bg-slate-900/60 p-3 shadow-inner">
                    <textarea
                      rows={3}
                      value={productAgentInput}
                      onChange={(e) => setProductAgentInput(e.target.value)}
                      onKeyDown={(event) => {
                        if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                          event.preventDefault();
                          if (!productAgentSending && productAgentInput.trim()) {
                            event.currentTarget.form?.requestSubmit();
                          }
                        }
                      }}
                      placeholder={`Ask anything about ${activeProductAgent.name}...`}
                      aria-label={`Ask about ${activeProductAgent.name}. Press Enter to send or Shift plus Enter for a new line.`}
                      disabled={productAgentSending}
                      className="w-full resize-none border-0 bg-transparent px-3 py-2 text-sm leading-6 text-slate-100 outline-none placeholder:text-slate-500 disabled:opacity-50"
                    />
                    <div className="mt-2 flex items-center justify-between gap-3 border-t border-slate-700/50 px-2 pt-3">
                      <span className="text-xs font-medium text-slate-400">
                        {productAgentSending ? 'Agent is thinking...' : 'Press Enter to send · Shift+Enter for a new line'}
                      </span>
                      <button
                        type="submit"
                        disabled={productAgentSending || !productAgentInput.trim()}
                        className="inline-flex items-center justify-center rounded-lg bg-gradient-to-r from-emerald-600 to-cyan-600 px-6 py-2.5 text-sm font-semibold text-white shadow-lg transition hover:-translate-y-0.5 hover:shadow-emerald-500/30 disabled:opacity-50 disabled:hover:translate-y-0"
                      >
                        {productAgentSending ? 'Sending...' : 'Send'}
                      </button>
                    </div>
                  </div>
                </form>
              </div>
            </div>
          </div>
        ) : null}

        {activeDemo ? (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/95 p-4 sm:p-8">
            <div className="flex h-full w-full max-w-7xl flex-col overflow-hidden rounded-[28px] border border-slate-700/70 bg-slate-950 shadow-[0_30px_90px_rgba(2,6,23,0.7)]">
              <div className="flex items-center justify-between border-b border-slate-700/70 px-5 py-4">
                <h4 className="text-lg font-semibold text-white">{activeDemo.title} Demo</h4>
                <button
                  type="button"
                  onClick={() => setActiveDemo(null)}
                  className="inline-flex items-center justify-center rounded-full border border-slate-700 bg-slate-900/80 px-4 py-2 text-sm font-semibold text-slate-200 transition hover:border-sky-400/35 hover:text-sky-100"
                >
                  Close
                </button>
              </div>
              <div className="min-h-0 flex-1 bg-black">
                <iframe
                  src={activeDemo.url}
                  title={`${activeDemo.title} demo video`}
                  className="h-full w-full"
                  allow="autoplay; fullscreen"
                  allowFullScreen
                />
              </div>
            </div>
          </div>
        ) : null}
      </article>
    </div>
  );
}

export default SolutionConsultantChat;
