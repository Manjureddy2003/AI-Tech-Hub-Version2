import { useEffect, useRef, useState } from 'react';
import { useAuth } from '../context/AuthContext';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');

export default function TermsAndConditionsModal() {
  const {
    termsModalOpen,
    termsAcceptanceRequired,
    acceptTerms,
    closeTermsModal,
    logout,
  } = useAuth();
  const scrollRef = useRef(null);
  const [terms, setTerms] = useState(null);
  const [error, setError] = useState('');
  const [hasReachedBottom, setHasReachedBottom] = useState(false);

  useEffect(() => {
    if (!termsModalOpen) return undefined;
    setHasReachedBottom(false);
    setError('');
    let ignore = false;

    fetch(`${API_BASE_URL}/api/v1/legal/terms`)
      .then(async (response) => {
        if (!response.ok) throw new Error('The terms could not be loaded. Please try again.');
        return response.json();
      })
      .then((data) => {
        if (!ignore) setTerms(data);
      })
      .catch((requestError) => {
        if (!ignore) setError(requestError.message);
      });

    return () => {
      ignore = true;
    };
  }, [termsModalOpen]);

  useEffect(() => {
    if (!termsModalOpen || !terms) return;
    const frame = window.requestAnimationFrame(() => {
      const element = scrollRef.current;
      if (!element) return;
      element.scrollTop = 0;
      if (element.scrollHeight <= element.clientHeight + 8) setHasReachedBottom(true);
    });
    return () => window.cancelAnimationFrame(frame);
  }, [terms, termsModalOpen]);

  useEffect(() => {
    if (!termsModalOpen || termsAcceptanceRequired) return undefined;
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') closeTermsModal();
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [closeTermsModal, termsAcceptanceRequired, termsModalOpen]);

  if (!termsModalOpen) return null;

  const handleScroll = (event) => {
    const element = event.currentTarget;
    if (element.scrollHeight - element.scrollTop - element.clientHeight <= 18) {
      setHasReachedBottom(true);
    }
  };

  return (
    <div
      className="fixed inset-0 z-[200] flex items-center justify-center bg-slate-950/80 p-3 backdrop-blur-md sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-labelledby="terms-dialog-title"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !termsAcceptanceRequired) closeTermsModal();
      }}
    >
      <section className="flex max-h-[94vh] w-full max-w-4xl flex-col overflow-hidden rounded-[28px] border border-violet-400/30 bg-[#080b17] text-slate-100 shadow-[0_32px_120px_rgba(2,6,23,0.8)]">
        <header className="flex items-start justify-between gap-4 border-b border-slate-700/70 px-5 py-5 sm:px-7">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.22em] text-violet-300">Legal agreement</p>
            <h2 id="terms-dialog-title" className="mt-2 text-xl font-bold sm:text-2xl">
              {terms?.title || 'AI Tech Hub Terms and Conditions'}
            </h2>
            <p className="mt-1 text-sm text-slate-400">
              {terms ? `Effective date: ${terms.effective_date}` : 'Loading the terms…'}
            </p>
          </div>
          {!termsAcceptanceRequired && (
            <button type="button" onClick={closeTermsModal} className="rounded-full border border-slate-600 px-4 py-2 text-sm font-semibold text-slate-200 hover:border-slate-400">
              Close
            </button>
          )}
        </header>

        <div
          ref={scrollRef}
          onScroll={handleScroll}
          tabIndex={0}
          className="min-h-0 flex-1 overflow-y-auto px-5 py-6 outline-none focus:ring-2 focus:ring-inset focus:ring-violet-400 sm:px-8"
          aria-label="Terms and conditions text. Scroll to the bottom to accept."
        >
          {error && <p className="rounded-xl border border-rose-400/30 bg-rose-500/10 p-4 text-rose-200">{error}</p>}
          {!terms && !error && <p className="text-slate-300">Loading terms and conditions…</p>}
          {terms && (
            <article className="space-y-7">
              {terms.introduction.map((item) => (
                <section key={item.title} className="rounded-2xl border border-amber-400/25 bg-amber-400/5 p-5">
                  <h3 className="text-base font-bold text-amber-200">{item.title}</h3>
                  <p className="mt-3 whitespace-pre-line text-sm leading-7 text-slate-200">{item.body}</p>
                </section>
              ))}
              {terms.sections.map((section) => (
                <section key={section.title}>
                  <h3 className="text-lg font-bold text-white">{section.title}</h3>
                  <p className="mt-3 whitespace-pre-line text-sm leading-7 text-slate-300">{section.body}</p>
                </section>
              ))}
              <div className="rounded-2xl border border-emerald-400/25 bg-emerald-400/5 p-5 text-center text-sm font-semibold text-emerald-200">
                You have reached the end of the Terms and Conditions.
              </div>
            </article>
          )}
        </div>

        <footer className="border-t border-slate-700/70 bg-slate-950/80 px-5 py-4 sm:px-7">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p className={`text-sm font-semibold ${hasReachedBottom ? 'text-emerald-300' : 'text-amber-200'}`}>
                {hasReachedBottom ? 'Terms reviewed — you can now accept.' : 'Scroll from top to bottom to enable acceptance.'}
              </p>
              <a href={`${API_BASE_URL}/api/v1/legal/terms.pdf`} target="_blank" rel="noreferrer" className="mt-1 inline-block text-xs text-violet-300 underline underline-offset-4 hover:text-violet-200">
                Open Terms and Conditions PDF
              </a>
            </div>
            {termsAcceptanceRequired ? (
              <div className="flex items-center gap-3">
                <button type="button" onClick={logout} className="rounded-xl border border-slate-600 px-4 py-3 text-sm font-semibold text-slate-300 hover:border-slate-400">
                  Log out
                </button>
                <button type="button" onClick={acceptTerms} disabled={!terms || !hasReachedBottom} className="rounded-xl bg-gradient-to-r from-violet-500 to-fuchsia-500 px-5 py-3 text-sm font-bold text-white shadow-lg shadow-violet-950/40 transition enabled:hover:-translate-y-0.5 disabled:cursor-not-allowed disabled:opacity-40">
                  Accept and continue
                </button>
              </div>
            ) : (
              <button type="button" onClick={closeTermsModal} className="rounded-xl bg-gradient-to-r from-violet-500 to-fuchsia-500 px-5 py-3 text-sm font-bold text-white">
                Done
              </button>
            )}
          </div>
        </footer>
      </section>
    </div>
  );
}
