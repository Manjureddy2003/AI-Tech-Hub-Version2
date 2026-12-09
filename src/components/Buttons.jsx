import { ArrowRightIcon } from './Icons';

const baseClasses =
  'inline-flex items-center justify-center gap-2 rounded-full px-6 py-3 text-sm font-semibold transition-all duration-300 focus:outline-none focus:ring-4 focus:ring-offset-2 focus:ring-offset-transparent';

const primaryClasses =
  'bg-gradient-to-r from-blue-600 via-sky-500 to-violet-600 text-white shadow-lg shadow-blue-200/70 hover:-translate-y-0.5 hover:shadow-xl hover:shadow-blue-300/70 focus:ring-blue-200';

const secondaryClasses =
  'border border-slate-200 bg-white/90 text-slate-700 shadow-sm shadow-slate-200/70 hover:-translate-y-0.5 hover:border-blue-200 hover:text-blue-700 hover:shadow-lg hover:shadow-slate-200/80 focus:ring-slate-200';

function sharedProps(className = '', fullWidth = false) {
  return `${baseClasses} ${fullWidth ? 'w-full sm:w-auto' : ''} ${className}`.trim();
}

export function PrimaryButton({
  children,
  href,
  className = '',
  fullWidth = false,
  icon = true,
  onClick,
  ...props
}) {
  const content = (
    <>
      <span>{children}</span>
      {icon ? <ArrowRightIcon className="h-4 w-4" /> : null}
    </>
  );

  const classes = `${sharedProps(className, fullWidth)} ${primaryClasses}`;

  const handleClick = (event) => {
    if (onClick) {
      onClick(event);
    }

    if (event.defaultPrevented) {
      return;
    }

    if (href && href.startsWith('#')) {
      const target = document.querySelector(href);
      if (target) {
        event.preventDefault();
        target.scrollIntoView({ behavior: 'smooth', block: 'start' });
        window.history.replaceState(null, '', href);
      }
    }
  };

  if (href) {
    return (
      <a href={href} className={classes} onClick={handleClick} {...props}>
        {content}
      </a>
    );
  }

  return (
    <button className={classes} onClick={onClick} {...props}>
      {content}
    </button>
  );
}

export function SecondaryButton({
  children,
  href,
  className = '',
  fullWidth = false,
  icon = false,
  onClick,
  ...props
}) {
  const content = (
    <>
      <span>{children}</span>
      {icon ? <ArrowRightIcon className="h-4 w-4" /> : null}
    </>
  );

  const classes = `${sharedProps(className, fullWidth)} ${secondaryClasses}`;

  const handleClick = (event) => {
    if (onClick) {
      onClick(event);
    }

    if (event.defaultPrevented) {
      return;
    }

    if (href && href.startsWith('#')) {
      const target = document.querySelector(href);
      if (target) {
        event.preventDefault();
        target.scrollIntoView({ behavior: 'smooth', block: 'start' });
        window.history.replaceState(null, '', href);
      }
    }
  };

  if (href) {
    return (
      <a href={href} className={classes} onClick={handleClick} {...props}>
        {content}
      </a>
    );
  }

  return (
    <button className={classes} onClick={onClick} {...props}>
      {content}
    </button>
  );
}
