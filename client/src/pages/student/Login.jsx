
import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  GraduationCap,
  Lock,
  Mail,
  Eye,
  EyeOff,
  ArrowRight,
  ShieldCheck,
  BookOpen,
  CalendarCheck,
  Sparkles,
  HelpCircle,
  X,
  CheckCircle2,
  Building2,
  AlertCircle,
  Home,
} from 'lucide-react';

export default function Login() {
  const navigate = useNavigate();

  const [emailOrId, setEmailOrId] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [isLoading, setIsLoading] = useState(false);

  const [toastMessage, setToastMessage] = useState(null);
  const [showForgotPassword, setShowForgotPassword] = useState(false);
  const [resetEmail, setResetEmail] = useState('');
  const [resetSubmitted, setResetSubmitted] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');

  // ==================== STUDENT LOGIN ====================
  const handleLogin = async (e) => {
    e.preventDefault();
    setErrorMessage('');

    if (!emailOrId.trim()) {
      setErrorMessage('Please enter your university email or student ID.');
      return;
    }

    if (!password) {
      setErrorMessage('Please enter your password.');
      return;
    }

    setIsLoading(true);

    try {
      const response = await fetch(
        'http://127.0.0.1:8000/api/auth/student/login',
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            email: emailOrId.trim(),
            password: password,
          }),
        }
      );

      let data;

      try {
        data = await response.json();
      } catch {
        data = {};
      }

      if (!response.ok) {
        throw new Error(
          data.detail || 'Login failed. Please check your credentials.'
        );
      }

      // Save authentication information
      localStorage.setItem('access_token', data.access_token);
      localStorage.setItem('user_type', data.user_type || 'student');
      localStorage.setItem('user_id', String(data.user_id));
      localStorage.setItem('user_name', data.name || '');
      localStorage.setItem(
        'user_email',
        data.email || emailOrId.trim()
      );

      // Success notification
      setToastMessage({
        type: 'success',
        title: 'Login Successful',
        desc: 'Redirecting to your Student Dashboard...',
      });

      // Navigate to dashboard
      navigate('/student/dashboard', { replace: true });

    } catch (error) {
      console.error('Student login error:', error);

      setErrorMessage(
        error.message ||
          'Unable to connect to the server. Please try again.'
      );
    } finally {
      setIsLoading(false);
    }
  };

  // ==================== FORGOT PASSWORD ====================
  const handleResetSubmit = (e) => {
    e.preventDefault();

    if (!resetEmail.trim()) {
      return;
    }

    setResetSubmitted(true);

    // Frontend demonstration only.
    // Connect this to your actual password-reset backend endpoint.
    setTimeout(() => {
      setResetSubmitted(false);
      setShowForgotPassword(false);

      setToastMessage({
        type: 'info',
        title: 'Reset Instructions',
        desc: 'If your email is registered, password recovery instructions will be sent.',
      });

      setResetEmail('');

      setTimeout(() => {
        setToastMessage(null);
      }, 4000);
    }, 1000);
  };

  // ==================== MAIN UI ====================
  return (
    <div className="min-h-screen bg-slate-50 text-slate-800 font-sans antialiased flex flex-col justify-between relative">

      {/* ==================== TOAST NOTIFICATION ==================== */}
      {toastMessage && (
        <div className="fixed top-5 right-5 z-50 max-w-md bg-white border border-slate-200 rounded-xl p-4 shadow-xl flex items-start gap-3 animate-in fade-in slide-in-from-top-4 duration-200">

          {toastMessage.type === 'success' ? (
            <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0 mt-0.5" />
          ) : (
            <AlertCircle className="w-5 h-5 text-blue-900 shrink-0 mt-0.5" />
          )}

          <div className="flex-1">
            <h4 className="text-sm font-bold text-slate-900">
              {toastMessage.title}
            </h4>

            <p className="text-xs text-slate-600 mt-0.5">
              {toastMessage.desc}
            </p>
          </div>

          <button
            type="button"
            onClick={() => setToastMessage(null)}
            className="text-slate-400 hover:text-slate-600"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* ==================== HEADER ==================== */}
      <header className="bg-white border-b border-slate-200 py-3.5 px-4 sm:px-8">
        <div className="max-w-7xl mx-auto flex items-center justify-between">

          {/* Home */}
          <div className="flex items-center gap-4">
            <button
              type="button"
              onClick={() => navigate('/')}
              className="flex items-center gap-1.5 text-xs font-semibold text-slate-600 hover:text-blue-900 transition-colors"
            >
              <Home className="w-4 h-4" />
              Home
            </button>
          </div>

          {/* Brand */}
          <div className="flex items-center gap-3">
            <div className="h-9 w-9 rounded-xl bg-blue-900 flex items-center justify-center text-white shadow-sm">
              <GraduationCap className="h-5 w-5 text-blue-200" />
            </div>

            <span className="text-lg font-extrabold tracking-tight text-slate-900">
              FacultyConnect <span className="text-blue-900">AI</span>
            </span>
          </div>

          {/* Portal Label */}
          <div className="hidden sm:flex items-center gap-2 text-xs text-slate-600">
            <Building2 className="w-4 h-4 text-slate-400" />

            <span className="font-semibold text-slate-700">
              University Student Portal
            </span>
          </div>

        </div>
      </header>

      {/* ==================== MAIN CONTENT ==================== */}
      <main className="flex-1 flex items-center justify-center p-4 sm:p-6 md:p-10">

        <div className="w-full max-w-5xl bg-white border border-slate-200 rounded-2xl shadow-xl overflow-hidden grid lg:grid-cols-12 min-h-[580px]">

          {/* ==================== LEFT SIDEBAR ==================== */}
          <div className="lg:col-span-5 bg-gradient-to-br from-blue-900 via-blue-900 to-slate-900 text-white p-8 sm:p-10 flex flex-col justify-between relative overflow-hidden">

            {/* Background Decoration */}
            <div className="absolute -right-10 -bottom-10 w-60 h-60 bg-blue-700/20 rounded-full blur-2xl pointer-events-none" />

            <div className="space-y-6 relative z-10">

              {/* Badge */}
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-blue-800/80 text-blue-200 text-xs font-semibold border border-blue-700/50">
                <Sparkles className="w-3.5 h-3.5" />
                <span>Student Academic Gateway</span>
              </div>

              {/* Welcome Text */}
              <div>
                <h2 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-white leading-snug">
                  Welcome back to your academic assistant.
                </h2>

                <p className="text-blue-100/90 text-xs sm:text-sm mt-2 leading-relaxed">
                  Sign in with your official university credentials to get
                  instant answers from course notes and schedule faculty
                  consultations.
                </p>
              </div>

              {/* Features */}
              <div className="space-y-4 pt-4 border-t border-blue-800/80">

                {/* Feature 1 */}
                <div className="flex items-start gap-3">
                  <div className="p-2 rounded-lg bg-blue-800/60 text-blue-200 border border-blue-700/40 shrink-0">
                    <Sparkles className="w-4 h-4" />
                  </div>

                  <div>
                    <h4 className="text-xs font-bold text-white">
                      Instant Academic Answers
                    </h4>

                    <p className="text-[11px] text-blue-200/80 mt-0.5">
                      Verified answers directly from approved syllabus and
                      lecture documents.
                    </p>
                  </div>
                </div>

                {/* Feature 2 */}
                <div className="flex items-start gap-3">
                  <div className="p-2 rounded-lg bg-blue-800/60 text-blue-200 border border-blue-700/40 shrink-0">
                    <CalendarCheck className="w-4 h-4" />
                  </div>

                  <div>
                    <h4 className="text-xs font-bold text-white">
                      Direct Consultation Slots
                    </h4>

                    <p className="text-[11px] text-blue-200/80 mt-0.5">
                      Book one-on-one office hour appointments with professors
                      seamlessly.
                    </p>
                  </div>
                </div>

                {/* Feature 3 */}
                <div className="flex items-start gap-3">
                  <div className="p-2 rounded-lg bg-blue-800/60 text-blue-200 border border-blue-700/40 shrink-0">
                    <BookOpen className="w-4 h-4" />
                  </div>

                  <div>
                    <h4 className="text-xs font-bold text-white">
                      Course Repository Access
                    </h4>

                    <p className="text-[11px] text-blue-200/80 mt-0.5">
                      Find assigned faculty contacts and guidelines by subject
                      expertise.
                    </p>
                  </div>
                </div>

              </div>
            </div>

            {/* Security Footer */}
            <div className="pt-8 border-t border-blue-800/80 flex items-center gap-2 text-xs text-blue-200/80 relative z-10">
              <ShieldCheck className="w-4 h-4 text-emerald-400" />

              <span>
                Secured by Single Sign-On (SSO) Protocol
              </span>
            </div>

          </div>

          {/* ==================== RIGHT LOGIN SECTION ==================== */}
          <div className="lg:col-span-7 p-8 sm:p-12 flex flex-col justify-center bg-white">

            <div className="max-w-md w-full mx-auto space-y-6">

              {/* Title */}
              <div>
                <div className="inline-block px-2.5 py-1 rounded bg-blue-50 text-blue-900 text-xs font-bold uppercase tracking-wider mb-2">
                  Student Sign In
                </div>

                <h1 className="text-2xl font-extrabold text-slate-900 tracking-tight">
                  Access Your Student Portal
                </h1>

                <p className="text-slate-500 text-xs sm:text-sm mt-1">
                  Enter your university email or student registration ID
                  to continue.
                </p>
              </div>

              {/* Error Banner */}
              {errorMessage && (
                <div className="p-3.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center gap-2 font-medium">
                  <AlertCircle className="w-4 h-4 shrink-0 text-rose-600" />

                  <span>{errorMessage}</span>
                </div>
              )}

              {/* ==================== LOGIN FORM ==================== */}
              <form onSubmit={handleLogin} className="space-y-4">

                {/* Email / Student ID */}
                <div className="space-y-1.5">
                  <label className="block text-xs font-bold text-slate-700 uppercase tracking-wide">
                    University Email / Student ID
                  </label>

                  <div className="relative">
                    <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                      <Mail className="w-4 h-4" />
                    </div>

                    <input
                      type="text"
                      value={emailOrId}
                      onChange={(e) => setEmailOrId(e.target.value)}
                      placeholder="student.name@university.edu or STU12345"
                      autoComplete="username"
                      required
                      className="w-full pl-10 pr-4 py-2.5 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900 placeholder:text-slate-400 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-900/20 focus:border-blue-900 transition-all font-medium"
                    />
                  </div>
                </div>

                {/* Password */}
                <div className="space-y-1.5">

                  <div className="flex items-center justify-between">
                    <label className="block text-xs font-bold text-slate-700 uppercase tracking-wide">
                      Password
                    </label>

                    <button
                      type="button"
                      onClick={() => {
                        setShowForgotPassword(true);
                        setResetSubmitted(false);
                      }}
                      className="text-xs font-semibold text-blue-900 hover:underline"
                    >
                      Forgot password?
                    </button>
                  </div>

                  <div className="relative">

                    {/* Lock Icon */}
                    <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                      <Lock className="w-4 h-4" />
                    </div>

                    {/* Password Input */}
                    <input
                      type={showPassword ? 'text' : 'password'}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Enter your password"
                      autoComplete="current-password"
                      required
                      className="w-full pl-10 pr-11 py-2.5 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900 placeholder:text-slate-400 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-900/20 focus:border-blue-900 transition-all font-medium"
                    />

                    {/* Show / Hide Password */}
                    <button
                      type="button"
                      onClick={() => setShowPassword(!showPassword)}
                      className="absolute inset-y-0 right-0 pr-3.5 flex items-center text-slate-400 hover:text-slate-600 transition-colors"
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                    >
                      {showPassword ? (
                        <EyeOff className="w-4 h-4" />
                      ) : (
                        <Eye className="w-4 h-4" />
                      )}
                    </button>

                  </div>
                </div>

                {/* Submit Button */}
                <button
                  type="submit"
                  disabled={isLoading}
                  className="w-full py-3 px-4 bg-blue-900 hover:bg-blue-800 active:bg-blue-950 text-white font-bold text-sm rounded-lg shadow-sm transition-all flex items-center justify-center gap-2 disabled:opacity-70 disabled:cursor-not-allowed mt-2"
                >
                  {isLoading ? (
                    <>
                      <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />

                      <span>Verifying Credentials...</span>
                    </>
                  ) : (
                    <>
                      <span>Sign In to Student Portal</span>

                      <ArrowRight className="w-4 h-4" />
                    </>
                  )}
                </button>

              </form>

              {/* Faculty Portal Link */}
              <div className="pt-5 border-t border-slate-200 text-center">
                <p className="text-xs text-slate-500">
                  Are you a faculty member?{' '}

                  <button
                    type="button"
                    onClick={() => navigate('/login/faculty')}
                    className="text-blue-900 font-bold hover:underline"
                  >
                    Switch to Faculty Portal
                  </button>
                </p>
              </div>

              {/* Support Box */}
              <div className="pt-4 border-t border-slate-100 flex items-start gap-2.5 p-3.5 bg-slate-50 rounded-lg border border-slate-200">
                <HelpCircle className="w-4 h-4 text-blue-900 shrink-0 mt-0.5" />

                <div className="text-xs text-slate-600 leading-relaxed">
                  <span className="font-semibold text-slate-800">
                    Need Portal Access?
                  </span>{' '}

                  Student accounts are automatically provisioned by the campus
                  IT registrar. Contact your campus administrator if you face
                  login issues.
                </div>
              </div>

            </div>
          </div>

        </div>
      </main>

      {/* ==================== FORGOT PASSWORD MODAL ==================== */}
      {showForgotPassword && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">

          <div className="bg-white rounded-2xl max-w-md w-full p-6 sm:p-8 border border-slate-200 shadow-2xl space-y-5 animate-in fade-in zoom-in-95 duration-150">

            {/* Modal Header */}
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">

              <div className="flex items-center gap-2">
                <div className="p-2 rounded-lg bg-blue-50 text-blue-900">
                  <Lock className="w-4 h-4" />
                </div>

                <h3 className="text-base font-bold text-slate-900">
                  Reset Student Password
                </h3>
              </div>

              <button
                type="button"
                onClick={() => setShowForgotPassword(false)}
                className="text-slate-400 hover:text-slate-600 p-1 rounded-md hover:bg-slate-100"
              >
                <X className="w-5 h-5" />
              </button>

            </div>

            {/* Reset Success */}
            {resetSubmitted ? (
              <div className="py-6 text-center space-y-3">

                <div className="w-12 h-12 bg-emerald-100 text-emerald-700 rounded-full flex items-center justify-center mx-auto">
                  <CheckCircle2 className="w-6 h-6" />
                </div>

                <h4 className="text-sm font-bold text-slate-900">
                  Recovery Email Sent
                </h4>

                <p className="text-xs text-slate-600 max-w-xs mx-auto leading-relaxed">
                  We've sent reset instructions to{' '}
                  <span className="font-semibold text-slate-800">
                    {resetEmail}
                  </span>{' '}
                  if it matches an active student record.
                </p>

              </div>
            ) : (

              /* Reset Form */
              <form onSubmit={handleResetSubmit} className="space-y-4">

                <p className="text-xs text-slate-600 leading-relaxed">
                  Enter your registered university email address. Password
                  recovery instructions will be sent if the account exists.
                </p>

                <div className="space-y-1.5">
                  <label className="block text-xs font-bold text-slate-700 uppercase tracking-wide">
                    University Email Address
                  </label>

                  <input
                    type="email"
                    required
                    value={resetEmail}
                    onChange={(e) => setResetEmail(e.target.value)}
                    placeholder="student.name@university.edu"
                    className="w-full px-3.5 py-2.5 bg-slate-50 border border-slate-300 rounded-lg text-sm text-slate-900 placeholder:text-slate-400 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-900/20 focus:border-blue-900"
                  />
                </div>

                {/* Modal Buttons */}
                <div className="flex items-center justify-end gap-2 pt-2">

                  <button
                    type="button"
                    onClick={() => setShowForgotPassword(false)}
                    className="px-4 py-2 text-xs font-semibold text-slate-600 hover:text-slate-800 rounded-lg"
                  >
                    Cancel
                  </button>

                  <button
                    type="submit"
                    disabled={resetSubmitted}
                    className="px-4 py-2 text-xs font-bold bg-blue-900 text-white hover:bg-blue-800 rounded-lg shadow-sm disabled:opacity-70"
                  >
                    Send Recovery Link
                  </button>

                </div>

              </form>
            )}

          </div>
        </div>
      )}

      {/* ==================== FOOTER ==================== */}
      <footer className="bg-white border-t border-slate-200 py-4 px-4 text-center text-xs text-slate-500">

        <div className="max-w-7xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-2">

          <span>
            © {new Date().getFullYear()} FacultyConnect AI • Official Student Authentication
          </span>

          <div className="flex gap-4 text-slate-500">
            <a
              href="#"
              className="hover:underline"
            >
              University IT Support
            </a>

            <span>•</span>

            <a
              href="#"
              className="hover:underline"
            >
              Privacy Policy
            </a>
          </div>

        </div>

      </footer>

    </div>
  );
}
