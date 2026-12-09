import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useAuth } from '../context/AuthContext';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');

const starterPrompts = [
  'How do I optimize my LinkedIn profile for tech jobs?',
  'I want to become a Data Scientist — where do I start?',
  'How do I prepare for a Python backend interview?',
  'Tips for salary negotiation as a fresher?',
  'What should I put in my Naukri profile summary?',
];

function formatMessage(text) {
  return text.split('\n').filter(Boolean);
}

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

function Bubble({ role, content }) {
  const isUser = role === 'user';

  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
      <div className={`flex max-w-[88%] gap-3 ${isUser ? 'flex-row-reverse' : 'flex-row'}`}>
        <div
          className={`mt-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-2xl text-xs font-bold shadow-lg ${
            isUser
              ? 'bg-slate-900 text-white shadow-slate-300/80'
              : 'bg-gradient-to-br from-cyan-400 via-blue-500 to-indigo-600 text-white shadow-blue-200/80'
          }`}
        >
          {isUser ? 'You' : 'AI'}
        </div>
        <div
          className={`rounded-[24px] px-4 py-3 text-sm leading-6 shadow-sm ${
            isUser
              ? 'rounded-tr-md bg-gradient-to-r from-blue-600 via-sky-500 to-indigo-600 text-white shadow-blue-200/70'
              : 'rounded-tl-md border border-slate-700/70 bg-slate-900/78 text-slate-100 shadow-[0_18px_40px_rgba(2,6,23,0.35)] backdrop-blur'
          }`}
        >
          {parseMessageBlocks(content).map((block, index) =>
            block.type === 'code' ? (
              <div key={`${role}-code-${index}`} className="my-2 overflow-hidden rounded-2xl border border-slate-800/10 bg-slate-950">
                <div className="border-b border-white/10 px-3 py-2 text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-300">
                  {block.language}
                </div>
                <pre className="overflow-x-auto px-4 py-3 text-xs leading-6 text-slate-100">
                  <code>{block.content}</code>
                </pre>
              </div>
            ) : (
              formatMessage(block.content).map((line, lineIndex) => (
                <p key={`${role}-text-${index}-${lineIndex}`}>{line}</p>
              ))
            ),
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

function AICareerChatbotCard() {
  const { isAuthenticated, openAuthModal, requireLogin, authorizedFetch } = useAuth();
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState('');
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState('');
  const [isExpanded, setIsExpanded] = useState(() =>
    typeof window !== 'undefined' && window.matchMedia('(max-width: 767px)').matches,
  );
  const scrollAreaRef = useRef(null);

  useEffect(() => {
    if (!scrollAreaRef.current) return;
    scrollAreaRef.current.scrollTop = scrollAreaRef.current.scrollHeight;
  }, [messages, isSending]);

  useEffect(() => {
    if (!isExpanded) return undefined;

    const previousBodyOverflow = document.body.style.overflow;
    const previousHtmlOverflow = document.documentElement.style.overflow;
    document.body.style.overflow = 'hidden';
    document.documentElement.style.overflow = 'hidden';

    const handleEscape = (event) => {
      if (event.key === 'Escape') {
        setIsExpanded(false);
      }
    };

    window.addEventListener('keydown', handleEscape);

    return () => {
      document.body.style.overflow = previousBodyOverflow;
      document.documentElement.style.overflow = previousHtmlOverflow;
      window.removeEventListener('keydown', handleEscape);
    };
  }, [isExpanded]);

  const sendMessage = async (rawQuestion) => {
    const trimmed = rawQuestion.trim();
    if (!trimmed || isSending) return;
    if (!isAuthenticated) {
      setError('Please log in to use the AI chatbot.');
      requireLogin('Please login to continue with AI Career Chatbot.');
      return;
    }

    setError('');
    setQuestion('');
    setMessages((current) => [...current, { role: 'user', content: trimmed }]);
    setIsSending(true);

    try {
      const response = await authorizedFetch(`${API_BASE_URL}/api/v1/chat`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ message: trimmed }),
      });

      if (!response.ok) {
        if (response.status === 401) {
          requireLogin('Please login to continue with AI Career Chatbot.');
          throw new Error('Please log in to continue using the AI chatbot.');
        }
        throw new Error('The chatbot is unavailable right now. Please try again in a moment.');
      }

      const data = await response.json();
      setMessages((current) => [...current, { role: 'assistant', content: data.answer }]);
    } catch (requestError) {
      setError(requestError.message || 'Something went wrong while contacting the chatbot.');
    } finally {
      setIsSending(false);
    }
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    await sendMessage(question);
  };

  const resetChat = () => {
    setMessages([]);
    setQuestion('');
    setError('');
    setIsSending(false);
  };

  const wrapperClasses = isExpanded
    ? 'fixed inset-0 z-[100] flex h-[100dvh] w-screen overflow-hidden bg-slate-950 sm:p-6 sm:backdrop-blur-sm'
    : '';

  const articleClasses = isExpanded
    ? 'mx-auto flex h-full min-h-0 w-full max-w-[1400px] flex-col overflow-hidden border-0 bg-[radial-gradient(circle_at_top_left,rgba(34,211,238,0.14),transparent_28%),radial-gradient(circle_at_top_right,rgba(99,102,241,0.18),transparent_28%),linear-gradient(180deg,rgba(9,14,30,0.98)_0%,rgba(8,18,36,0.98)_52%,rgba(7,16,30,1)_100%)] shadow-2xl shadow-slate-950/40 sm:rounded-[32px] sm:border sm:border-slate-700/70'
    : 'scroll-mt-28 overflow-hidden rounded-[32px] border border-slate-700/70 bg-[radial-gradient(circle_at_top_left,rgba(34,211,238,0.14),transparent_28%),radial-gradient(circle_at_top_right,rgba(99,102,241,0.18),transparent_28%),linear-gradient(180deg,rgba(9,14,30,0.94)_0%,rgba(8,18,36,0.92)_52%,rgba(7,16,30,0.96)_100%)] shadow-[0_30px_90px_rgba(2,6,23,0.55)]';

  const hasConversation = messages.length > 0 || isSending;
  const chatPanelHeight = isExpanded
    ? 'min-h-0 flex-1'
    : hasConversation
      ? 'h-[260px]'
      : 'min-h-[96px]';

  const chatbot = (
    <div className={wrapperClasses}>
      <article id="ai-chatbot" className={articleClasses}>
      <div className={`relative shrink-0 border-b border-slate-700/70 ${isExpanded ? 'px-4 pb-3 pt-4 sm:px-7 sm:pb-6 sm:pt-7' : 'px-7 pb-6 pt-7'}`}>
        <div className="absolute -left-8 top-6 h-24 w-24 rounded-full bg-cyan-500/20 blur-3xl" />
        <div className="absolute right-0 top-0 h-28 w-28 rounded-full bg-indigo-500/20 blur-3xl" />
        <div className="relative">
          <div className="flex items-start justify-between gap-4">
            <div className="inline-flex items-center gap-2 rounded-full border border-cyan-400/25 bg-slate-950/45 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.22em] text-cyan-200 shadow-sm">
              <span className="h-2 w-2 rounded-full bg-emerald-500" />
                AI Hub Assistant
            </div>
            <button
              type="button"
              onClick={() => setIsExpanded((current) => !current)}
              className="inline-flex items-center gap-2 rounded-full border border-slate-700 bg-slate-900/80 px-3 py-2 text-xs font-semibold text-slate-200 shadow-sm transition hover:-translate-y-0.5 hover:border-cyan-400/35 hover:text-cyan-200"
              aria-label={isExpanded ? 'Minimize chatbot' : 'Expand chatbot'}
              title={isExpanded ? 'Minimize chatbot' : 'Expand chatbot'}
            >
              <ExpandIcon expanded={isExpanded} />
              <span className={isExpanded ? 'hidden sm:inline' : ''}>{isExpanded ? 'Minimize' : 'Expand'}</span>
            </button>
          </div>
          <div className="mt-4">
            <div className="max-w-4xl">
              <h3 className={`${isExpanded ? 'text-lg sm:text-2xl' : 'text-2xl'} font-bold tracking-tight text-white`}>AI Career Chatbot</h3>
              <p className={`${isExpanded ? 'mt-1 hidden sm:block' : 'mt-3'} text-base leading-7 text-slate-300`}>
                Your intelligent career guide inside AI Tech Hub. Ask anything — programming doubts, career advice, LinkedIn and Naukri profile tips, interview prep, job search strategies, and more. It also guides you to the right tools on the platform.
              </p>
            </div>
          </div>
        </div>
      </div>

      <div className={isExpanded ? 'min-h-0 flex-1 p-0 sm:p-7' : 'p-5 sm:p-7'}>
        <div className={`${isExpanded ? 'flex h-full min-h-0 flex-col rounded-none border-x-0 border-b-0 sm:rounded-[28px] sm:border' : 'overflow-hidden rounded-[28px] border'} border-slate-700/70 bg-[linear-gradient(180deg,rgba(15,23,42,0.88)_0%,rgba(10,18,34,0.94)_100%)] shadow-[0_24px_70px_rgba(2,6,23,0.45)] backdrop-blur`}>
          <div className="flex items-center justify-between border-b border-slate-700/70 bg-slate-950/35 px-4 py-3">
            <div className="flex items-center gap-2">
              <span className="h-2.5 w-2.5 rounded-full bg-rose-400" />
              <span className="h-2.5 w-2.5 rounded-full bg-amber-400" />
              <span className="h-2.5 w-2.5 rounded-full bg-emerald-400" />
            </div>
            <span className="rounded-full border border-slate-700 bg-slate-900/80 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.2em] text-slate-300 shadow-sm">
              AI Career Chatbot
            </span>
          </div>

          <div
            ref={scrollAreaRef}
            className={`${chatPanelHeight} space-y-4 overflow-y-auto bg-[linear-gradient(180deg,rgba(15,23,42,0.22),rgba(10,18,34,0.08))] px-4 py-5 sm:px-5`}
          >
            {messages.map((message, index) => (
              <Bubble key={`${message.role}-${index}`} role={message.role} content={message.content} />
            ))}

            {isSending ? (
              <div className="flex justify-start">
                <div className="flex items-center gap-3 rounded-2xl rounded-tl-md border border-slate-700/70 bg-slate-900/80 px-4 py-3 text-sm text-slate-300 shadow-sm">
                  <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-cyan-500" />
                  <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-blue-500 [animation-delay:120ms]" />
                  <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-indigo-500 [animation-delay:240ms]" />
                </div>
              </div>
            ) : null}
          </div>

          <div className={`shrink-0 border-t border-slate-700/70 bg-slate-950/25 ${isExpanded ? 'px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3 sm:p-4' : 'p-4'}`}>
            <form onSubmit={handleSubmit} className="space-y-3">
              {!isAuthenticated ? (
                <div className="rounded-[24px] border border-sky-400/25 bg-sky-500/10 px-4 py-4 text-sm leading-6 text-sky-100">
                  Log in to ask questions, save your session, and use the protected GPT-powered chatbot.
                  <button
                    type="button"
                    onClick={() => requireLogin('Please login to continue with AI Career Chatbot.')}
                    className="mt-3 inline-flex items-center justify-center rounded-full border border-sky-400/25 bg-slate-900/80 px-4 py-2 text-sm font-semibold text-sky-200 transition hover:border-sky-300/40 hover:bg-slate-900"
                  >
                    Login to Continue
                  </button>
                </div>
              ) : null}
              <div className="rounded-[24px] border border-slate-700/70 bg-slate-900/60 p-2 shadow-inner shadow-slate-950/40">
                <textarea
                  rows={isExpanded ? 2 : 3}
                  value={question}
                  onChange={(event) => setQuestion(event.target.value)}
                  onKeyDown={(event) => {
                    if (
                      event.key === 'Enter'
                      && !event.shiftKey
                      && !event.nativeEvent.isComposing
                    ) {
                      event.preventDefault();
                      if (isAuthenticated && !isSending && question.trim()) {
                        event.currentTarget.form?.requestSubmit();
                      }
                    }
                  }}
                  placeholder="Ask about careers, LinkedIn, interview prep, coding, AI roadmaps, job search, salary tips..."
                  aria-label="Message AI Career Chatbot. Press Enter to send or Shift plus Enter for a new line."
                  title="Press Enter to send. Use Shift+Enter for a new line."
                  disabled={!isAuthenticated}
                  className="w-full resize-none border-0 bg-transparent px-3 py-2 text-sm leading-6 text-slate-100 outline-none placeholder:text-slate-500"
                />
                <div className="flex flex-col gap-3 border-t border-slate-700/70 px-2 pt-3 sm:flex-row sm:items-center sm:justify-between">
                  <span className={`${isExpanded ? 'hidden sm:block' : ''} text-xs font-medium text-slate-400`}>Career, coding, LinkedIn, Naukri, interviews & more</span>
                  <div className="grid w-full grid-cols-2 gap-2 sm:flex sm:w-auto sm:items-center">
                    <button
                      type="button"
                      onClick={resetChat}
                      className="inline-flex w-full items-center justify-center whitespace-nowrap rounded-full border border-slate-700 bg-slate-950/80 px-3 py-2.5 text-sm font-semibold text-slate-200 shadow-sm transition hover:-translate-y-0.5 hover:border-cyan-400/35 hover:text-cyan-200 sm:w-auto sm:px-4"
                    >
                      Reset Chat
                    </button>
                    <button
                      type="submit"
                      disabled={!isAuthenticated || isSending || !question.trim()}
                      className="inline-flex w-full items-center justify-center whitespace-nowrap rounded-full bg-gradient-to-r from-cyan-500 via-blue-600 to-indigo-600 px-3 py-2.5 text-sm font-semibold text-white shadow-lg shadow-blue-200/70 transition hover:-translate-y-0.5 hover:shadow-xl disabled:cursor-not-allowed disabled:opacity-60 sm:w-auto sm:px-5"
                    >
                      {isSending ? 'Thinking...' : 'Ask AI Bot'}
                    </button>
                  </div>
                </div>
              </div>
              {error ? (
                <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
                  {error}
                </div>
              ) : null}
            </form>
          </div>
        </div>

      </div>
    </article>
    </div>
  );

  return isExpanded ? createPortal(chatbot, document.body) : chatbot;
}

export default AICareerChatbotCard;
