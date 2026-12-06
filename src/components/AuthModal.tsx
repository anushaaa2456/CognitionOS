import React, { useState } from 'react';
import { Lock, LogIn, LogOut, Sparkles, UserPlus, X } from 'lucide-react';
import { HAS_REMOTE_API } from '../api/client';
import { useCognition } from '../state/CognitionContext';

export const AuthModal: React.FC = () => {
  const {
    authModalOpen,
    setAuthModalOpen,
    loginUser,
    registerUser,
    loginDemoUser,
    signOut,
    backendMode,
    currentUser,
  } = useCognition();

  const [mode, setMode] = useState<'login' | 'register'>('register');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  if (!authModalOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSubmitting(true);
    try {
      if (mode === 'login') {
        await loginUser(email.trim(), password);
      } else {
        await registerUser(email.trim(), password, fullName.trim() || 'Student');
      }
      setFullName('');
      setEmail('');
      setPassword('');
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Authentication failed');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/35 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl border border-[#E6E3DA] p-6 max-w-md w-full space-y-5 shadow-xl">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="font-serif-editorial text-xl font-semibold text-[#171B26]">
              {mode === 'register' ? 'Create Your Academic Workspace' : 'Sign In to CognitionOS'}
            </h2>
            <p className="text-xs text-[#5A6272] mt-0.5">
              Each account has isolated subjects, PDFs, PYQs, and cognitive models.
            </p>
          </div>
          {(currentUser || backendMode !== 'live') && (
            <button
              type="button"
              onClick={() => setAuthModalOpen(false)}
              className="p-1 rounded-lg text-[#5A6272] hover:bg-[#F6F5F1] cursor-pointer"
              aria-label="Close authentication modal"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>

        {/* Mode toggle */}
        <div className="grid grid-cols-2 gap-2 p-1 rounded-xl bg-[#F6F5F1] border border-[#E6E3DA]">
          <button
            type="button"
            onClick={() => {
              setMode('register');
              setErrorMsg(null);
            }}
            className={`py-1.5 rounded-lg text-xs font-medium cursor-pointer flex items-center justify-center gap-1.5 ${
              mode === 'register' ? 'bg-white text-[#171B26] shadow-xs' : 'text-[#5A6272]'
            }`}
          >
            <UserPlus className="w-3.5 h-3.5" />
            Create Account
          </button>
          <button
            type="button"
            onClick={() => {
              setMode('login');
              setErrorMsg(null);
            }}
            className={`py-1.5 rounded-lg text-xs font-medium cursor-pointer flex items-center justify-center gap-1.5 ${
              mode === 'login' ? 'bg-white text-[#171B26] shadow-xs' : 'text-[#5A6272]'
            }`}
          >
            <LogIn className="w-3.5 h-3.5" />
            Sign In
          </button>
        </div>

        {backendMode === 'live' && currentUser && (
          <div className="p-3 rounded-lg bg-teal-50/70 border border-teal-200 text-xs text-teal-900 flex items-center justify-between gap-2">
            <div>
              <div className="font-semibold">
                {currentUser.email === 'aarav@cognitionos.edu'
                  ? 'Viewing Shared Demo Student (Aarav)'
                  : `Signed in as ${currentUser.full_name}`}
              </div>
              <div className="text-[11px] text-teal-800">
                {currentUser.email === 'aarav@cognitionos.edu'
                  ? 'Create an account below for your own isolated cloud workspace.'
                  : currentUser.email}
              </div>
            </div>
            <button
              type="button"
              onClick={signOut}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-white hover:bg-teal-100/60 border border-teal-200 text-[11px] font-medium text-teal-900 cursor-pointer shrink-0"
            >
              <LogOut className="w-3 h-3" />
              Sign Out
            </button>
          </div>
        )}

        {backendMode !== 'live' && (
          <div className="p-3 rounded-lg bg-[#FAF9F5] border border-[#E6E3DA] text-xs text-[#374151] space-y-1">
            <div className="font-semibold text-[#171B26]">
              {HAS_REMOTE_API ? 'Local FastAPI Backend Offline' : 'Hosted Frontend Demo Mode'}
            </div>
            <p className="text-[#5A6272] leading-relaxed">
              {HAS_REMOTE_API
                ? 'Start Uvicorn on port 8000 to persist multi-user accounts, or continue below in client-side Demo Workspace mode.'
                : 'Running CognitionOS adaptive scoring, exam scheduling, cognitive grading, and knowledge graph engines in browser storage. Multi-user cloud accounts are disabled on this static frontend deployment.'}
            </p>
          </div>
        )}

        {errorMsg && (
          <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-800">
            {errorMsg}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-3 text-sm">
          {mode === 'register' && (
            <div>
              <label className="block text-xs font-medium text-[#5A6272] mb-1">Full Name</label>
              <input
                required
                placeholder="e.g. Priya Sharma"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="w-full px-3 py-2 rounded-lg border border-[#E6E3DA] text-sm"
              />
            </div>
          )}

          <div>
            <label className="block text-xs font-medium text-[#5A6272] mb-1">University Email</label>
            <input
              required
              type="email"
              placeholder="student@university.edu"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-[#E6E3DA] text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-[#5A6272] mb-1">Password</label>
            <input
              required
              minLength={6}
              type="password"
              placeholder="Minimum 6 characters"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-[#E6E3DA] text-sm"
            />
          </div>

          <button
            type="submit"
            disabled={submitting || backendMode !== 'live'}
            className="w-full py-2.5 rounded-lg bg-[#3D5AFE] hover:bg-[#3048D9] disabled:opacity-50 text-white text-sm font-medium inline-flex items-center justify-center gap-2 cursor-pointer"
          >
            <Lock className="w-4 h-4" />
            {submitting
              ? 'Authenticating…'
              : mode === 'register'
              ? 'Create Isolated Account'
              : 'Sign In'}
          </button>
        </form>

        <div className="pt-3 border-t border-[#EFECE5] flex items-center justify-between gap-2">
          <span className="text-[11px] text-[#5A6272]">
            {backendMode === 'live' ? 'Want to inspect sample data?' : 'Explore seeded semester & engines'}
          </span>
          <button
            type="button"
            disabled={submitting}
            onClick={() => void loginDemoUser()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#FAF9F5] hover:bg-[#ECE9E0] border border-[#E6E3DA] text-xs font-medium text-[#171B26] cursor-pointer"
          >
            <Sparkles className="w-3.5 h-3.5 text-[#3D5AFE]" />
            {backendMode === 'live' ? 'Use Demo Student (Aarav)' : 'Continue in Demo Workspace'}
          </button>
        </div>
      </div>
    </div>
  );
};
