import { useEffect, useRef, useState } from 'react';
import { useAuth } from '../context/AuthContext';
import './AuthModal.css';

const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID || '';

function AuthModal() {
  const {
    authModalOpen,
    authMode,
    closeAuthModal,
    login,
    signup,
    googleLogin,
    requestPasswordReset,
    resetPassword,
  } = useAuth();
  const [mode, setMode] = useState(authMode);
  const [formData, setFormData] = useState({ name: '', email: '', password: '', confirmPassword: '' });
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const googleButtonRef = useRef(null);

  useEffect(() => {
    setMode(authMode);
    setShowPassword(false);
    setError('');
    setMessage('');
  }, [authMode]);

  useEffect(() => {
    if (!authModalOpen) return undefined;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const onEscape = (event) => {
      if (event.key === 'Escape') closeAuthModal();
    };
    window.addEventListener('keydown', onEscape);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener('keydown', onEscape);
    };
  }, [authModalOpen, closeAuthModal]);

  useEffect(() => {
    if (!authModalOpen || !['login', 'signup'].includes(mode) || !GOOGLE_CLIENT_ID) return undefined;
    let cancelled = false;

    const renderGoogleButton = () => {
      if (cancelled || !googleButtonRef.current || !window.google?.accounts?.id) return;
      googleButtonRef.current.replaceChildren();
      window.google.accounts.id.initialize({
        client_id: GOOGLE_CLIENT_ID,
        callback: async (response) => {
          if (!response?.credential) return;
          setError('');
          setMessage('');
          setIsSubmitting(true);
          try {
            await googleLogin(response.credential);
            setFormData({ name: '', email: '', password: '', confirmPassword: '' });
          } catch (googleError) {
            setError(googleError.message || 'Google authentication failed.');
          } finally {
            setIsSubmitting(false);
          }
        },
      });
      window.google.accounts.id.renderButton(googleButtonRef.current, {
        type: 'standard',
        theme: 'filled_black',
        size: 'large',
        shape: 'rectangular',
        text: 'continue_with',
        width: Math.min(368, googleButtonRef.current.clientWidth || 368),
      });
    };

    const existingScript = document.getElementById('google-identity-services');
    if (existingScript) {
      if (window.google?.accounts?.id) renderGoogleButton();
      else existingScript.addEventListener('load', renderGoogleButton, { once: true });
    } else {
      const script = document.createElement('script');
      script.id = 'google-identity-services';
      script.src = 'https://accounts.google.com/gsi/client';
      script.async = true;
      script.defer = true;
      script.addEventListener('load', renderGoogleButton, { once: true });
      document.head.appendChild(script);
    }

    return () => {
      cancelled = true;
    };
  }, [authModalOpen, mode]);

  if (!authModalOpen) return null;

  const changeMode = (nextMode) => {
    setMode(nextMode);
    setError('');
    setMessage('');
    setShowPassword(false);
    setFormData((current) => ({ ...current, password: '', confirmPassword: '' }));
  };

  const handleChange = (field, value) => {
    setFormData((current) => ({ ...current, [field]: value }));
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError('');
    setMessage('');
    setIsSubmitting(true);

    try {
      if (mode === 'forgot') {
        setMessage(await requestPasswordReset(formData.email));
      } else if (mode === 'reset') {
        if (formData.password !== formData.confirmPassword) throw new Error('The passwords do not match.');
        const resetToken = new URLSearchParams(window.location.search).get('reset_token') || '';
        const successMessage = await resetPassword(resetToken, formData.password);
        setFormData({ name: '', email: '', password: '', confirmPassword: '' });
        setMode('login');
        setMessage(successMessage);
      } else if (mode === 'signup') {
        await signup({ name: formData.name, email: formData.email, password: formData.password });
        setFormData({ name: '', email: '', password: '', confirmPassword: '' });
      } else {
        await login({ email: formData.email, password: formData.password });
        setFormData({ name: '', email: '', password: '', confirmPassword: '' });
      }
    } catch (submitError) {
      setError(submitError.message || 'Authentication failed.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const title = mode === 'signup' ? 'Create your account' : mode === 'forgot' ? 'Reset your password' : mode === 'reset' ? 'Choose a new password' : 'Welcome back';
  const submitLabel = mode === 'signup' ? 'Create account' : mode === 'forgot' ? 'Send reset link' : mode === 'reset' ? 'Reset password' : 'Log in';
  const showEmail = mode !== 'reset';
  const showPasswordFields = !['forgot'].includes(mode);
  const showGoogle = ['login', 'signup'].includes(mode);

  return (
    <div className="auth-v7-overlay" role="presentation">
      <div className="auth-v7-orbit" aria-hidden="true" />
      <div className="auth-v7-card" role="dialog" aria-modal="true" aria-labelledby="auth-v7-title">
        <div className="auth-v7-top-row">
          <div className="auth-v7-brand"><span className="auth-v7-brand-mark" aria-hidden="true" /><span>AI TECH HUB</span></div>
          <button type="button" onClick={closeAuthModal} className="auth-v7-close" aria-label="Close authentication dialog">
            <svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" stroke="currentColor" strokeWidth="2" strokeLinecap="round" /></svg>
          </button>
        </div>

        <span className="auth-v7-eyebrow"><i aria-hidden="true" />SECURE ACCESS</span>
        <h1 id="auth-v7-title">{title}</h1>
        <p className="auth-v7-lede">
          {mode === 'forgot' ? 'Enter your account email and we will send a secure, time-limited reset link.' : mode === 'reset' ? 'Enter and confirm the new password for your AI Tech Hub account.' : mode === 'signup' ? <>Create one account for your <b>roadmap</b>, <b>mentor agent</b>, and <b>resume builder</b>.</> : <>Sign in to continue with your <b>roadmap</b>, <b>mentor agent</b>, and <b>resume builder</b>.</>}
        </p>

        <form onSubmit={handleSubmit}>
          {mode === 'signup' ? <label className="auth-v7-field"><span>Full name</span><input type="text" value={formData.name} onChange={(event) => handleChange('name', event.target.value)} placeholder="Your full name" autoComplete="name" required /></label> : null}
          {showEmail ? <label className="auth-v7-field"><span>Email address</span><input type="email" value={formData.email} onChange={(event) => handleChange('email', event.target.value)} placeholder="you@example.com" autoComplete="email" required /></label> : null}
          {showPasswordFields ? (
            <label className="auth-v7-field">
              <span>{mode === 'reset' ? 'New password' : 'Password'}</span>
              <div className="auth-v7-password-wrap">
                <input type={showPassword ? 'text' : 'password'} value={formData.password} onChange={(event) => handleChange('password', event.target.value)} placeholder="Minimum 8 characters" autoComplete={mode === 'login' ? 'current-password' : 'new-password'} minLength={8} required />
                <button type="button" className="auth-v7-password-toggle" onClick={() => setShowPassword((current) => !current)} aria-label={showPassword ? 'Hide password' : 'Show password'} aria-pressed={showPassword}>
                  <svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7-10-7-10-7z" stroke="currentColor" strokeWidth="1.7" /><circle cx="12" cy="12" r="3" stroke="currentColor" strokeWidth="1.7" /></svg>
                </button>
              </div>
            </label>
          ) : null}
          {mode === 'reset' ? <label className="auth-v7-field"><span>Confirm new password</span><input type={showPassword ? 'text' : 'password'} value={formData.confirmPassword} onChange={(event) => handleChange('confirmPassword', event.target.value)} placeholder="Enter the password again" autoComplete="new-password" minLength={8} required /></label> : null}

          {mode === 'login' ? <div className="auth-v7-options"><label><input type="checkbox" defaultChecked /> Remember me</label><button type="button" onClick={() => changeMode('forgot')}>Forgot password?</button></div> : null}
          {error ? <div className="auth-v7-error" role="alert">{error}</div> : null}
          {message ? <div className="auth-v7-success" role="status">{message}</div> : null}
          <button type="submit" disabled={isSubmitting} className="auth-v7-submit"><span>{isSubmitting ? 'Please wait…' : submitLabel}</span>{!isSubmitting ? <svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg> : null}</button>
        </form>

        {showGoogle ? (
          <>
            <div className="auth-v7-divider">OR</div>
            {GOOGLE_CLIENT_ID ? <div ref={googleButtonRef} className="auth-v7-google-slot" aria-label="Continue with Google" /> : <div className="auth-v7-error">Google login needs VITE_GOOGLE_CLIENT_ID.</div>}
          </>
        ) : null}

        <p className="auth-v7-switch">
          {mode === 'login' ? <>New here? <button type="button" onClick={() => changeMode('signup')}>Create an account</button></> : mode === 'signup' ? <>Already have an account? <button type="button" onClick={() => changeMode('login')}>Log in</button></> : <button type="button" onClick={() => changeMode('login')}>Back to login</button>}
        </p>
      </div>
    </div>
  );
}

export default AuthModal;
