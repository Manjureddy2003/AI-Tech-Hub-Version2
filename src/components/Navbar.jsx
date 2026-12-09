import { useState } from 'react';
import { PrimaryButton } from './Buttons';
import { CloseIcon, MenuIcon } from './Icons';
import { useAuth } from '../context/AuthContext';

const navLinks = [
  { label: 'Home', href: '#home' },
  { label: 'Roadmaps', href: '#roadmaps' },
  { label: 'Resume Builder', href: '#resume-builder' },
  { label: 'AI Chatbot', href: '#ai-chatbot' },
  { label: 'AI Products', href: '#projects' },
  { label: 'Contact', href: '#contact' },
];

function Navbar() {
  const [isOpen, setIsOpen] = useState(false);
  const { isAuthenticated, user, openAuthModal, requireLogin, logout } = useAuth();

  const handleNavClick = (event, link) => {
    if (typeof window === 'undefined') return;

    const protectedLinks = new Set(['#roadmaps', '#resume-builder', '#ai-chatbot', '#projects']);
    if (protectedLinks.has(link.href) && !isAuthenticated) {
      event.preventDefault();
      requireLogin(`Please login to continue with ${link.label}.`);
      setIsOpen(false);
      return;
    }

    if (link.href === '#resume-builder') {
      event.preventDefault();
      window.dispatchEvent(new CustomEvent('open-resume-builder'));
      window.history.replaceState(null, '', link.href);
      document.querySelector(link.href)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      setIsOpen(false);
      return;
    }

    if (link.href === '#ai-chatbot') {
      event.preventDefault();
      window.dispatchEvent(new CustomEvent('open-ai-chatbot'));
      window.history.replaceState(null, '', link.href);
      document.querySelector('#product-highlights')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      setIsOpen(false);
      return;
    }

    if (link.href === '#projects') {
      event.preventDefault();
      window.dispatchEvent(new CustomEvent('focus-ai-products-card'));
      window.history.replaceState(null, '', link.href);
      document.querySelector(link.href)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      setIsOpen(false);
      return;
    }

    if (link.href === '#roadmaps') {
      event.preventDefault();
      window.dispatchEvent(new CustomEvent('open-roadmaps-library', { detail: { query: 'AI Engineer roadmap' } }));
      window.history.replaceState(null, '', '#roadmaps');
      document.querySelector('#roadmaps')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      setIsOpen(false);
      return;
    }

    setIsOpen(false);
  };

  return (
    <header className="sticky top-0 z-50 border-b border-white/70 bg-slate-50/80 backdrop-blur-xl">
      <nav className="mx-auto flex max-w-7xl items-center justify-between px-4 py-4 sm:px-6 lg:px-8">
        <a href="#home" className="flex items-center gap-3">
          <img src="/ai-tech-hub-logo.svg" alt="AI TECH HUB" className="h-12 w-auto sm:h-14" />
        </a>

        <div className="hidden items-center gap-8 lg:flex">
          {navLinks.map((link) => (
            <a
              key={link.label}
              href={link.href}
              onClick={(event) => handleNavClick(event, link)}
              className="text-sm font-medium text-slate-600 transition-colors duration-200 hover:text-blue-700"
            >
              {link.label}
            </a>
          ))}
        </div>

        <div className="hidden items-center gap-3 lg:flex">
          {isAuthenticated ? (
            <>
              <span className="text-sm font-semibold text-slate-600">
                {user?.name ? `Hi, ${user.name.split(' ')[0]}` : 'Logged in'}
              </span>
              <button
                type="button"
                onClick={logout}
                className="inline-flex items-center justify-center rounded-full border border-slate-200 bg-white px-5 py-3 text-sm font-semibold text-slate-600 shadow-sm transition hover:border-blue-200 hover:text-blue-700"
              >
                Logout
              </button>
            </>
          ) : (
            <PrimaryButton onClick={() => openAuthModal('signup')} icon={false}>Login / Signup</PrimaryButton>
          )}
        </div>

        <button
          type="button"
          aria-label={isOpen ? 'Close menu' : 'Open menu'}
          onClick={() => setIsOpen((value) => !value)}
          className="inline-flex h-11 w-11 items-center justify-center rounded-full border border-slate-200 bg-white text-slate-700 shadow-sm transition hover:border-blue-200 hover:text-blue-700 lg:hidden"
        >
          {isOpen ? <CloseIcon className="h-5 w-5" /> : <MenuIcon className="h-5 w-5" />}
        </button>
      </nav>

      {isOpen ? (
        <div className="border-t border-slate-200 bg-white lg:hidden">
          <div className="mx-auto flex max-w-7xl flex-col gap-2 px-4 py-4 sm:px-6">
            {navLinks.map((link) => (
              <a
                key={link.label}
                href={link.href}
                onClick={(event) => handleNavClick(event, link)}
                className="rounded-2xl px-4 py-3 text-sm font-medium text-slate-700 transition hover:bg-slate-50 hover:text-blue-700"
              >
                {link.label}
              </a>
            ))}
            {isAuthenticated ? (
              <button
                type="button"
                onClick={() => {
                  logout();
                  setIsOpen(false);
                }}
                className="mt-2 inline-flex w-full items-center justify-center rounded-full border border-slate-200 bg-white px-5 py-3 text-sm font-semibold text-slate-600 shadow-sm transition hover:border-blue-200 hover:text-blue-700"
              >
                Logout
              </button>
            ) : (
              <PrimaryButton
                fullWidth
                className="mt-2"
                icon={false}
                onClick={() => {
                  openAuthModal('signup');
                  setIsOpen(false);
                }}
              >
                Login / Signup
              </PrimaryButton>
            )}
          </div>
        </div>
      ) : null}
    </header>
  );
}

export default Navbar;
