const defaultIconProps = {
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.8,
  strokeLinecap: 'round',
  strokeLinejoin: 'round',
  viewBox: '0 0 24 24',
};

function IconWrapper({ className = 'h-6 w-6', children, viewBox = '0 0 24 24' }) {
  return (
    <svg {...defaultIconProps} viewBox={viewBox} className={className} aria-hidden="true">
      {children}
    </svg>
  );
}

export function LogoMark({ className = 'h-10 w-10' }) {
  return (
    <svg viewBox="0 0 64 64" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="ath-mark" x1="10" y1="8" x2="54" y2="56" gradientUnits="userSpaceOnUse">
          <stop stopColor="#22D3EE" />
          <stop offset="0.45" stopColor="#5B43E7" />
          <stop offset="0.7" stopColor="#D633C7" />
          <stop offset="1" stopColor="#FF8A1E" />
        </linearGradient>
      </defs>
      <circle cx="32" cy="32" r="16" fill="url(#ath-mark)" />
      <circle cx="32" cy="32" r="19.5" stroke="url(#ath-mark)" strokeWidth="3.5" />
      <g stroke="url(#ath-mark)" strokeWidth="3" strokeLinecap="round">
        <path d="M32 11V4" />
        <path d="M32 60v-7" />
        <path d="M11 32H4" />
        <path d="M60 32h-7" />
        <path d="m17.5 17.5-5-5" />
        <path d="m46.5 17.5 5-5" />
        <path d="m17.5 46.5-5 5" />
        <path d="m46.5 46.5 5 5" />
      </g>
      <g fill="url(#ath-mark)">
        <circle cx="32" cy="4" r="3.2" />
        <circle cx="32" cy="60" r="3.2" />
        <circle cx="4" cy="32" r="3.2" />
        <circle cx="60" cy="32" r="3.2" />
        <circle cx="12.5" cy="12.5" r="3" />
        <circle cx="51.5" cy="12.5" r="3" />
        <circle cx="12.5" cy="51.5" r="3" />
        <circle cx="51.5" cy="51.5" r="3" />
      </g>
      <g stroke="#fff" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
        <path d="M31.5 21c-6 0-10 4.3-10 10v2c0 5.7 4 10 10 10" />
        <path d="M32.5 21c6 0 10 4.3 10 10v2c0 5.7-4 10-10 10" />
        <path d="M32 21v22" />
        <path d="M25 25c-2.5 0-4 1.4-4.6 3.6" />
        <path d="M39 25c2.5 0 4 1.4 4.6 3.6" />
        <path d="M24.5 33c2.6.2 4.1 1.3 5.5 3.2" />
        <path d="M39.5 33c-2.6.2-4.1 1.3-5.5 3.2" />
      </g>
    </svg>
  );
}

export function MenuIcon({ className }) {
  return (
    <IconWrapper className={className}>
      <path d="M4 7h16" />
      <path d="M4 12h16" />
      <path d="M4 17h16" />
    </IconWrapper>
  );
}

export function CloseIcon({ className }) {
  return (
    <IconWrapper className={className}>
      <path d="m6 6 12 12" />
      <path d="M18 6 6 18" />
    </IconWrapper>
  );
}

export function ArrowRightIcon({ className }) {
  return (
    <IconWrapper className={className}>
      <path d="M5 12h14" />
      <path d="m13 6 6 6-6 6" />
    </IconWrapper>
  );
}

export function SparklesIcon({ className }) {
  return (
    <IconWrapper className={className}>
      <path d="M12 3v5" />
      <path d="M12 16v5" />
      <path d="M4.93 4.93 8.46 8.46" />
      <path d="m15.54 15.54 3.53 3.53" />
      <path d="M3 12h5" />
      <path d="M16 12h5" />
      <path d="m4.93 19.07 3.53-3.53" />
      <path d="m15.54 8.46 3.53-3.53" />
    </IconWrapper>
  );
}

export function HomeIcon({ className = 'h-6 w-6' }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="ath-home-bg" x1="4" y1="3" x2="20" y2="21" gradientUnits="userSpaceOnUse">
          <stop stopColor="#2563EB" />
          <stop offset="1" stopColor="#22D3EE" />
        </linearGradient>
        <linearGradient id="ath-home-gloss" x1="8" y1="5" x2="16" y2="11" gradientUnits="userSpaceOnUse">
          <stop stopColor="rgba(255,255,255,0.9)" />
          <stop offset="1" stopColor="rgba(255,255,255,0.15)" />
        </linearGradient>
      </defs>
      <circle cx="12" cy="12" r="10" fill="url(#ath-home-bg)" />
      <circle cx="12" cy="12" r="9.1" fill="none" stroke="#1D4ED8" strokeWidth="0.9" />
      <path d="M6.7 10.8 12 6.4l5.3 4.4" fill="none" stroke="#fff" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M8.4 10.3V17h7.2v-6.7" fill="#fff" />
      <path d="M11.2 13.2h1.6V17h-1.6z" fill="url(#ath-home-bg)" opacity="0.9" />
      <path d="M7 6.2c1.8-1.2 4-1.8 6.5-1.8 2.1 0 3.8.5 5.2 1.4-.7 2-2.4 3.1-5.1 3.1H9.8C8.3 8.9 7.4 8 7 6.2Z" fill="url(#ath-home-gloss)" />
    </svg>
  );
}

export function MentorIcon({ className = 'h-6 w-6' }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="ath-mentor-bg" x1="4" y1="3" x2="20" y2="21" gradientUnits="userSpaceOnUse">
          <stop stopColor="#1D4ED8" />
          <stop offset="1" stopColor="#93C5FD" />
        </linearGradient>
      </defs>
      <circle cx="12" cy="12" r="10" fill="url(#ath-mentor-bg)" />
      <circle cx="12" cy="12" r="9.1" fill="none" stroke="#1E3A8A" strokeWidth="0.9" />
      <rect x="7" y="4.8" width="10" height="3.2" rx="1.2" fill="#2559A7" />
      <path d="M9.2 6.4h1.2m3.2 0h1.2" stroke="#fff" strokeWidth="1.1" strokeLinecap="round" />
      <circle cx="8.2" cy="11" r="2.1" fill="#FCD34D" />
      <path d="M5.9 16.4c.5-1.8 1.6-2.8 3.2-2.8s2.7 1 3.2 2.8" fill="#2563EB" />
      <circle cx="15.8" cy="12.2" r="1.7" fill="#FDBA74" />
      <path d="M13.9 16.8c.5-1.4 1.4-2.1 2.7-2.1 1.2 0 2 .7 2.5 2.1" fill="#F97316" />
      <path d="M10.1 11.3h2.2l.8 1.4.8-1.4h2.1" fill="none" stroke="#fff" strokeWidth="1.1" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M10.6 13.5h4.8v2.7l-2.4-1.2-2.4 1.2Z" fill="#fff" opacity="0.95" />
      <path d="M4.9 10.4h2.1" stroke="#fff" strokeWidth="1.1" strokeLinecap="round" />
      <path d="M17.8 9.4l1.5-1" stroke="#FBBF24" strokeWidth="1.1" strokeLinecap="round" />
    </svg>
  );
}

export function AIProductsIcon({ className = 'h-6 w-6' }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="ath-products-bg" x1="4" y1="3" x2="20" y2="21" gradientUnits="userSpaceOnUse">
          <stop stopColor="#1D4ED8" />
          <stop offset="1" stopColor="#BFDBFE" />
        </linearGradient>
      </defs>
      <circle cx="12" cy="12" r="10" fill="url(#ath-products-bg)" />
      <circle cx="12" cy="12" r="9.1" fill="none" stroke="#1E3A8A" strokeWidth="0.9" />
      <rect x="6.2" y="4.7" width="11.6" height="2.8" rx="1.1" fill="#2B5FAF" />
      <path d="M8.3 6.1h7.4" stroke="#fff" strokeWidth="0.95" strokeLinecap="round" />
      <rect x="8.1" y="9" width="7.8" height="4.9" rx="2.2" fill="#EFF6FF" stroke="#1E3A8A" strokeWidth="0.8" />
      <circle cx="10.5" cy="11.4" r="0.9" fill="#60A5FA" />
      <circle cx="13.5" cy="11.4" r="0.9" fill="#93C5FD" />
      <path d="M10.7 13.1c.4.4.8.6 1.3.6.5 0 .9-.2 1.3-.6" fill="none" stroke="#1E3A8A" strokeWidth="0.8" strokeLinecap="round" />
      <path d="M7 10.4H5.4M7 12.4H5.4M18.6 10.4H17M18.6 12.4H17" stroke="#1E3A8A" strokeWidth="0.8" strokeLinecap="round" />
      <rect x="3.8" y="9.3" width="2.1" height="3.2" rx="0.5" fill="#DBEAFE" stroke="#1E3A8A" strokeWidth="0.7" />
      <path d="M4.3 10.2h1.1M4.3 11.1h1.1" stroke="#1E3A8A" strokeWidth="0.7" strokeLinecap="round" />
      <rect x="18.1" y="9.3" width="2.1" height="3.2" rx="0.5" fill="#DBEAFE" stroke="#1E3A8A" strokeWidth="0.7" />
      <path d="M18.6 10.2h1.1M18.6 11.1h1.1" stroke="#1E3A8A" strokeWidth="0.7" strokeLinecap="round" />
      <rect x="10.7" y="15.6" width="2.6" height="2.8" rx="0.5" fill="#FBBF24" stroke="#1E3A8A" strokeWidth="0.7" />
      <path d="M11.3 16.4h1.4M11.3 17.3h1.4" stroke="#1E3A8A" strokeWidth="0.7" strokeLinecap="round" />
      <path d="M12 14v1.6M9 16.2l1.7-.8M15 16.2l-1.7-.8" stroke="#1E3A8A" strokeWidth="0.8" strokeLinecap="round" />
      <circle cx="12" cy="7.9" r="0.5" fill="#F59E0B" />
      <circle cx="8.8" cy="16.3" r="0.5" fill="#F59E0B" />
      <circle cx="15.2" cy="16.3" r="0.5" fill="#F59E0B" />
    </svg>
  );
}

export function ResumeIcon({ className }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="ath-resume-ring" x1="3" y1="3" x2="21" y2="21" gradientUnits="userSpaceOnUse">
          <stop stopColor="#22C1F1" />
          <stop offset="0.55" stopColor="#6D5AE6" />
          <stop offset="1" stopColor="#E11DCA" />
        </linearGradient>
      </defs>
      <circle cx="12" cy="12" r="10" fill="none" stroke="url(#ath-resume-ring)" strokeWidth="1.6" />
      <path d="M8 5.8h6a2 2 0 0 1 2 2v8.6a2 2 0 0 1-2 2H8.6a2 2 0 0 1-2-2V7.2A1.4 1.4 0 0 1 8 5.8Z" fill="none" stroke="url(#ath-resume-ring)" strokeWidth="1.3" strokeLinejoin="round" />
      <path d="M8 5.8v2a1.2 1.2 0 0 1-1.2 1.2H6.6" fill="none" stroke="url(#ath-resume-ring)" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M9.1 10.1h2.9M9.1 12.2h4.7M9.1 14.2h3.7" stroke="url(#ath-resume-ring)" strokeWidth="1.1" strokeLinecap="round" />
      <circle cx="13.5" cy="9.7" r="0.95" fill="url(#ath-resume-ring)" />
      <path d="M12.4 11.2c.4-.7 1-.9 1.5-.9.7 0 1.2.3 1.6.9" fill="none" stroke="url(#ath-resume-ring)" strokeWidth="0.95" strokeLinecap="round" />
      <path d="M8.8 16.1 10 15l1.1.7 1.5-1.4" fill="none" stroke="url(#ath-resume-ring)" strokeWidth="0.95" strokeLinecap="round" strokeLinejoin="round" />
      <path d="m15.2 14.8 2.2 2.2" stroke="url(#ath-resume-ring)" strokeWidth="1.3" strokeLinecap="round" />
      <path d="m14.2 17 1.1-3.2 2.1 2.1-3.2 1.1Z" fill="none" stroke="url(#ath-resume-ring)" strokeWidth="1.1" strokeLinejoin="round" />
    </svg>
  );
}

export function ChatbotIcon({ className }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <circle cx="12" cy="12" r="10" fill="#0B1558" />
      <path d="M12 4.6v2" fill="none" stroke="#fff" strokeWidth="1.2" strokeLinecap="round" />
      <circle cx="12" cy="4" r="0.8" fill="#fff" />
      <rect x="7.1" y="7.2" width="9.8" height="7.5" rx="3.2" fill="#F8FAFC" />
      <rect x="8.6" y="8.7" width="6.8" height="3.9" rx="1.7" fill="#0B1558" />
      <circle cx="10.5" cy="10.6" r="0.6" fill="#22D3EE" />
      <circle cx="13.5" cy="10.6" r="0.6" fill="#22D3EE" />
      <path d="M9 16.4c.8-.8 1.8-1.2 3-1.2 1.1 0 2.1.4 3 1.2" fill="#E2E8F0" />
      <path d="M6.8 10.2h.8M16.4 10.2h.8" fill="none" stroke="#D6DEE8" strokeWidth="1.1" strokeLinecap="round" />
      <path d="M15.8 5.3h3.1a1.6 1.6 0 0 1 1.6 1.6 1.6 1.6 0 0 1-1.6 1.6h-1l-.9 1v-1h-1.2a1.6 1.6 0 0 1 0-3.2Z" fill="#22D3EE" />
      <path d="M16.7 7h1.5" fill="none" stroke="#0B1558" strokeWidth="0.95" strokeLinecap="round" />
      <path d="M17.45 6.3v1.4" fill="none" stroke="#0B1558" strokeWidth="0.95" strokeLinecap="round" />
    </svg>
  );
}

export function RoadmapIcon({ className }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <path
        d="M3 5.5h12.5a3.5 3.5 0 0 1 0 7H8.5a3.5 3.5 0 0 0 0 7H17"
        fill="none"
        stroke="#263238"
        strokeWidth="1.9"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="3.5" cy="5.5" r="1.6" fill="#8B5CF6" />
      <circle cx="12.2" cy="5.5" r="1.6" fill="#22C55E" />
      <circle cx="9.6" cy="12.5" r="1.6" fill="#2196F3" />
      <circle cx="7.2" cy="19.5" r="1.6" fill="#D1D5DB" />
      <circle cx="18.2" cy="19.5" r="1.1" fill="#FBBF24" />
      <path d="M18.8 13.8v5.7" fill="none" stroke="#263238" strokeWidth="1.9" strokeLinecap="round" />
      <path d="M19 13.8h3.2l-1.2 1.4 1.2 1.4H19" fill="#FBBF24" stroke="#FBBF24" strokeLinejoin="round" />
    </svg>
  );
}

export function ProjectsIcon({ className }) {
  return (
    <IconWrapper className={className}>
      <path d="M7 6h10a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2Z" />
      <path d="M9 18v2" />
      <path d="M15 18v2" />
      <path d="M9 10h6" />
      <path d="M9 13h4" />
    </IconWrapper>
  );
}

export function StepRoadmapIcon({ className }) {
  return (
    <IconWrapper className={className}>
      <path d="M12 20c4 0 7-3 7-7V4h-9c-4 0-7 3-7 7v9h9Z" />
      <path d="M8 8h7" />
      <path d="M8 12h5" />
      <path d="M8 16h3" />
    </IconWrapper>
  );
}

export function StepProjectsIcon({ className }) {
  return (
    <IconWrapper className={className}>
      <path d="M5 7.5 12 4l7 3.5L12 11 5 7.5Z" />
      <path d="M5 12.5 12 16l7-3.5" />
      <path d="M5 17.5 12 21l7-3.5" />
      <path d="M12 11v10" />
    </IconWrapper>
  );
}

export function StepResumeIcon({ className }) {
  return (
    <IconWrapper className={className}>
      <path d="M7 3.5h7l4 4V20a1.5 1.5 0 0 1-1.5 1.5h-9A1.5 1.5 0 0 1 6 20V5A1.5 1.5 0 0 1 7.5 3.5Z" />
      <path d="M14 3.5V8h4" />
      <path d="M9 12h6" />
      <path d="M9 15h6" />
      <circle cx="16.2" cy="18.2" r="2.1" />
    </IconWrapper>
  );
}

export function StepJobIcon({ className }) {
  return (
    <IconWrapper className={className}>
      <path d="M9 6V4.75A1.75 1.75 0 0 1 10.75 3h2.5A1.75 1.75 0 0 1 15 4.75V6" />
      <path d="M4.5 7h15A1.5 1.5 0 0 1 21 8.5v8A1.5 1.5 0 0 1 19.5 18h-15A1.5 1.5 0 0 1 3 16.5v-8A1.5 1.5 0 0 1 4.5 7Z" />
      <path d="m9.5 12 1.7 1.7 3.3-3.4" />
    </IconWrapper>
  );
}

export function PaymentIcon({ className }) {
  return (
    <IconWrapper className={className}>
      <rect x="3" y="5.5" width="18" height="13" rx="2.5" />
      <path d="M3 9.5h18" />
      <path d="M7 14.5h3.5" />
      <path d="M16.5 13v3" />
      <path d="M15 14.5h3" />
    </IconWrapper>
  );
}

export function StarIcon({ className }) {
  return (
    <IconWrapper className={className}>
      <path d="m12 3 2.8 5.67 6.27.91-4.53 4.42 1.07 6.24L12 17.23 6.39 20.24l1.07-6.24L2.93 9.58l6.27-.91L12 3Z" />
    </IconWrapper>
  );
}

export function CheckCircleIcon({ className }) {
  return (
    <IconWrapper className={className}>
      <circle cx="12" cy="12" r="9" />
      <path d="m8.5 12.5 2.2 2.2 4.8-5.1" />
    </IconWrapper>
  );
}

export function LinkedinIcon({ className }) {
  return (
    <IconWrapper className={className}>
      <path d="M7.2 9.1v7.7" />
      <path d="M7.2 6.6a.95.95 0 1 1 0 1.9.95.95 0 0 1 0-1.9Z" />
      <path d="M11.5 16.8V12.3a2.2 2.2 0 0 1 4.4 0v4.5" />
      <path d="M11.5 13.3v-4.2" />
    </IconWrapper>
  );
}

export function InstagramIcon({ className }) {
  return (
    <IconWrapper className={className}>
      <rect x="4" y="4" width="16" height="16" rx="4" />
      <circle cx="12" cy="12" r="3.5" />
      <circle cx="17" cy="7" r="0.8" fill="currentColor" stroke="none" />
    </IconWrapper>
  );
}

export function MailIcon({ className }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <path d="M6 6.5h12a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H8.6" fill="none" stroke="#263238" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
      <path d="m7 8 5 4.3L17 8.1" fill="none" stroke="#263238" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
      <path d="m7.7 12.6 2.4-2M16.4 12.6l-2.3-1.9" fill="none" stroke="#263238" strokeWidth="1.4" strokeLinecap="round" />
      <path d="M4.7 10.1c1-.8 1.8-1.2 2.4-1.2.7 0 1.2.4 1.7 1l.7.8-.8 1a6.8 6.8 0 0 0 3.2 3.2l1-.8.8.7c.7.5 1 .9 1 1.6 0 .7-.4 1.5-1.3 2.4-.6.7-1.3 1-2 .9-1.7-.2-3.6-1.3-5.6-3.3-2-2-3.1-3.9-3.3-5.6-.1-.7.2-1.4.9-2Z" fill="none" stroke="#5EB7F2" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function PhoneIcon({ className }) {
  return (
    <IconWrapper className={className}>
      <path d="M7.7 4.8h2.1l1.2 3.1-1.5 1.8a14 14 0 0 0 4.8 4.8l1.8-1.5 3.1 1.2v2.1a1.4 1.4 0 0 1-1.4 1.4h-.7C10.8 17.7 6.3 13.2 6.3 7V6.2a1.4 1.4 0 0 1 1.4-1.4Z" />
    </IconWrapper>
  );
}

export function SettingsIcon({ className }) {
  return (
    <IconWrapper className={className}>
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.7 1.7 0 0 0 .34 1.88l.06.06-2.86 2.86-.06-.06A1.7 1.7 0 0 0 15 19.4a1.7 1.7 0 0 0-1 .6 1.7 1.7 0 0 0-.4 1.1V21H9.55v-.09A1.7 1.7 0 0 0 8.5 19.4a1.7 1.7 0 0 0-1.88.34l-.06.06-2.86-2.86.06-.06A1.7 1.7 0 0 0 4.1 15a1.7 1.7 0 0 0-.6-1 1.7 1.7 0 0 0-1.1-.4H2.3V9.55h.1A1.7 1.7 0 0 0 4.1 8.5a1.7 1.7 0 0 0-.34-1.88l-.06-.06L6.56 3.7l.06.06A1.7 1.7 0 0 0 8.5 4.1a1.7 1.7 0 0 0 1-.6 1.7 1.7 0 0 0 .4-1.1V2.3h4.05v.1A1.7 1.7 0 0 0 15 4.1a1.7 1.7 0 0 0 1.88-.34l.06-.06 2.86 2.86-.06.06A1.7 1.7 0 0 0 19.4 8.5a1.7 1.7 0 0 0 .6 1 1.7 1.7 0 0 0 1.1.4h.1v4.05h-.1A1.7 1.7 0 0 0 19.4 15Z" />
    </IconWrapper>
  );
}
