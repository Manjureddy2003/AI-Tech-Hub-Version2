import { useAuth } from '../context/AuthContext';

function AuthNotice() {
  const { authNotice } = useAuth();

  if (!authNotice) return null;

  return (
    <div className="pointer-events-none fixed right-4 top-24 z-[90] max-w-sm rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm font-semibold text-amber-900 shadow-xl shadow-amber-100/70">
      {authNotice}
    </div>
  );
}

export default AuthNotice;
