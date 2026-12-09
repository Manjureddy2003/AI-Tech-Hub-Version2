import { lazy, Suspense, useEffect, useState } from 'react';
import Home from './pages/Home';
import AuthModal from './components/AuthModal';
import AuthNotice from './components/AuthNotice';
import TermsAndConditionsModal from './components/TermsAndConditionsModal';

const AdminDashboard = lazy(() => import('./pages/AdminDashboard'));

function App() {
  const isAdminRoute = () => /^\/admin(?:\/|$)/.test(window.location.pathname) || /^#admin(?:\/|$)/.test(window.location.hash);
  const [adminRoute, setAdminRoute] = useState(isAdminRoute);
  useEffect(() => {
    const update = () => setAdminRoute(isAdminRoute());
    window.addEventListener('hashchange', update);
    window.addEventListener('popstate', update);
    return () => { window.removeEventListener('hashchange', update); window.removeEventListener('popstate', update); };
  }, []);
  if (adminRoute) return <Suspense fallback={<div role="status">Loading admin workspace…</div>}><AdminDashboard /></Suspense>;
  return (
    <>
      <Home />
      <AuthNotice />
      <AuthModal />
      <TermsAndConditionsModal />
    </>
  );
}

export default App;
