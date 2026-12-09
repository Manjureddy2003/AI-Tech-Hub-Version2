import { PrimaryButton, SecondaryButton } from './Buttons';
import { useAuth } from '../context/AuthContext';

function CTA() {
  const { isAuthenticated, requireLogin } = useAuth();

  const guardProtectedClick = (label) => (event) => {
    if (isAuthenticated) return;
    event.preventDefault();
    requireLogin(`Please login to continue with ${label}.`);
  };

  return (
    <section id="contact" className="scroll-mt-28 py-24 sm:py-28">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="relative overflow-hidden rounded-[36px] bg-slate-950 px-6 py-12 text-white shadow-[0_30px_80px_rgba(15,23,42,0.22)] sm:px-10 lg:px-14 lg:py-16">
          <div className="absolute inset-0 bg-[radial-gradient(circle_at_top_left,rgba(56,189,248,0.28),transparent_30%),radial-gradient(circle_at_bottom_right,rgba(124,58,237,0.34),transparent_36%)]" />
          <div className="absolute -right-20 top-6 h-44 w-44 rounded-full border border-white/10" />
          <div className="absolute -left-12 bottom-4 h-32 w-32 rounded-full border border-white/10" />

          <div className="relative mx-auto max-w-3xl text-center">
            <span className="inline-flex items-center rounded-full border border-white/15 bg-white/10 px-4 py-1 text-xs font-semibold uppercase tracking-[0.24em] text-blue-100">
              Final Call To Action
            </span>
            <h2 className="mt-6 text-3xl font-extrabold tracking-tight sm:text-4xl lg:text-5xl">
              Ready to Build AI Solutions and Grow Your Career?
            </h2>
            <p className="mt-5 text-base leading-8 text-slate-300 sm:text-lg">
              Learn, build, and grow with practical AI tools, career guidance, and real-world solutions.
            </p>

            <div className="mt-8 flex flex-col justify-center gap-4 sm:flex-row">
              <PrimaryButton href="#resume-builder" onClick={guardProtectedClick('Start Learning')}>Start Learning</PrimaryButton>
              <SecondaryButton
                href="mailto:admin@aitechhub.in?subject=AI%20Tech%20Hub%20Early%20Access"
                className="border-white/20 bg-white/10 text-white hover:border-white/30 hover:bg-white/15 hover:text-white"
                icon
              >
                Join Early Access
              </SecondaryButton>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

export default CTA;
