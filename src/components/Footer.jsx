import { LinkedinIcon, MailIcon, PhoneIcon } from './Icons';

const productLinks = [
  { label: 'Roadmaps', href: '#roadmaps' },
  { label: 'Resume Builder', href: '#resume-builder' },
  { label: 'AI Chatbot', href: '#ai-chatbot' },
  { label: 'AI Products', href: '#projects' },
];

const companyLinks = [
  { label: 'About Us', href: '#home' },
  { label: 'Contact', href: '#contact' },
];

const resourceLinks = [
  {
    label: 'LinkedIn',
    href: 'https://www.linkedin.com/company/aitechub1/?viewAsMember=true',
    icon: LinkedinIcon,
  },
  {
    label: 'Email',
    href: 'mailto:admin@aitechhub.in',
    icon: MailIcon,
  },
  {
    label: '8431655068',
    href: 'tel:8431655068',
    icon: PhoneIcon,
  },
];

function Footer() {
  return (
    <footer className="border-t border-slate-200 bg-white/90">
      <div className="mx-auto grid max-w-7xl gap-10 px-4 py-16 sm:px-6 lg:grid-cols-[1.1fr_0.9fr_0.9fr_0.9fr] lg:px-8">
        <div className="max-w-sm">
          <a href="#home" className="flex items-center gap-3">
            <img src="/ai-tech-hub-logo.svg" alt="AI TECH HUB" className="h-14 w-auto" />
          </a>
          <p className="mt-5 text-sm leading-7 text-slate-600">
            We focus on turning real-world problems into AI-powered solutions while helping individuals build strong careers in technology.
          </p>
          <p className="mt-4 text-sm leading-7 text-slate-600">
            Our platform offers career guidance, practical projects, and ready-to-use AI tools, enabling you to learn, build, and earn with AI.
          </p>
        </div>

        <div>
          <h3 className="text-sm font-bold uppercase tracking-[0.24em] text-slate-400">Product</h3>
          <ul className="mt-5 space-y-3">
            {productLinks.map((link) => (
              <li key={link.label}>
                <a href={link.href} className="text-sm text-slate-600 transition hover:text-blue-700">
                  {link.label}
                </a>
              </li>
            ))}
          </ul>
        </div>

        <div>
          <h3 className="text-sm font-bold uppercase tracking-[0.24em] text-slate-400">Company</h3>
          <ul className="mt-5 space-y-3">
            {companyLinks.map((link) => (
              <li key={link.label}>
                <a href={link.href} className="text-sm text-slate-600 transition hover:text-blue-700">
                  {link.label}
                </a>
              </li>
            ))}
          </ul>
        </div>

        <div>
          <h3 className="text-sm font-bold uppercase tracking-[0.24em] text-slate-400">Resources</h3>
          <ul className="mt-5 space-y-3">
            {resourceLinks.map((link) => {
              const Icon = link.icon;

              return (
                <li key={link.label}>
                  <a
                    href={link.href}
                    target={link.href.startsWith('http') ? '_blank' : undefined}
                    rel={link.href.startsWith('http') ? 'noreferrer' : undefined}
                    className="inline-flex items-center gap-2 text-sm text-slate-600 transition hover:text-blue-700"
                  >
                    <Icon className="h-4 w-4" />
                    {link.label}
                  </a>
                </li>
              );
            })}
          </ul>
        </div>
      </div>

      <div className="border-t border-slate-200 bg-slate-50/80">
        <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-6 text-sm text-slate-500 sm:px-6 md:flex-row md:items-center md:justify-between lg:px-8">
          <p>© 2026 AI TECH HUB. All rights reserved.</p>
          <p>Student career guidance, resume tools, AI chatbot, and AI products powered by FastAPI and Azure OpenAI.</p>
        </div>
      </div>
    </footer>
  );
}

export default Footer;
