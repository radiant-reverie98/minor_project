
import React, { useState } from 'react';
import {
    Bot,
    Mail,
    Lock,
    Eye,
    EyeOff,
    ArrowRight,
    ShieldCheck,
    HelpCircle,
    Home,
} from 'lucide-react';

export default function FacultyLogin({ onLoginSuccess, onSwitchToStudent }) {
    const [email, setEmail] = useState('');
    const [password, setPassword] = useState('');
    const [showPassword, setShowPassword] = useState(false);
    const [isLoading, setIsLoading] = useState(false);
    const [showForgotModal, setShowForgotModal] = useState(false);

    const handleLogin = async (e) => {
        e.preventDefault();

        if (!email.trim() || !password) {
            return;
        }

        setIsLoading(true);

        try {
            const response = await fetch(
                'http://127.0.0.1:8000/api/auth/faculty/login',
                {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({
                        email: email.trim(),
                        password: password,
                    }),
                }
            );

            const data = await response.json();

            if (!response.ok) {
                throw new Error(
                    data.detail || 'Login failed. Please check your credentials.'
                );
            }

            // Save faculty authentication details
            localStorage.setItem('access_token', data.access_token);
            localStorage.setItem('user_type', 'faculty');
            localStorage.setItem('user_id', String(data.user_id));
            localStorage.setItem('user_name', data.name);
            localStorage.setItem(
                'user_email',
                data.email || email.trim()
            );

            // Faculty information for dashboard
            const facultyData = {
                id: data.user_id,
                name: data.name,
                email: data.email || email.trim(),
                user_type: 'faculty',
            };

            // Notify Router.jsx
            if (onLoginSuccess) {
                onLoginSuccess(facultyData);
            }

        } catch (error) {
            alert(
                error.message ||
                'Unable to connect to the server. Please try again.'
            );
        } finally {
            setIsLoading(false);
        }
    };

    return (
        <div className="min-h-screen bg-slate-100 flex flex-col font-sans text-slate-800">

            {/* Header */}
            <header className="bg-white border-b border-slate-200 py-3.5 px-4 sm:px-8">
                <div className="max-w-7xl mx-auto flex items-center justify-between">

                    {/* Home Button + Faculty Portal */}
                    <div className="flex items-center gap-4">
                        <button
                            type="button"
                            onClick={() => window.location.href = '/'}
                            className="flex items-center gap-1.5 text-xs font-semibold text-slate-600 hover:text-blue-900 transition-colors"
                        >
                            <Home className="w-4 h-4" />
                            Home
                        </button>

                        <div className="flex items-center gap-2 text-xs text-slate-600">
                            <ShieldCheck className="w-4 h-4 text-slate-400" />
                            <span className="font-semibold text-slate-700">
                                University Faculty Portal
                            </span>
                        </div>
                    </div>

                    {/* FacultyConnect Branding */}
                    <div className="flex items-center gap-3">
                        <div className="h-9 w-9 rounded-xl bg-blue-900 flex items-center justify-center text-white shadow-sm">
                            <Bot className="h-5 w-5 text-blue-200" />
                        </div>

                        <span className="text-lg font-extrabold tracking-tight text-slate-900">
                            FacultyConnect <span className="text-blue-900">AI</span>
                        </span>
                    </div>

                </div>
            </header>

            {/* Main */}
            <main className="flex-1 flex items-center justify-center p-4">
                <div className="max-w-md w-full bg-white rounded-2xl border border-slate-200 shadow-xl overflow-hidden">

                    {/* Header Banner */}
                    <div className="p-6 bg-gradient-to-r from-blue-950 to-blue-900 text-white relative">

                        <div className="absolute top-4 right-4 flex items-center gap-1.5 px-2.5 py-1 bg-blue-800/80 rounded-full text-[11px] font-semibold tracking-wide border border-blue-700">
                            <ShieldCheck className="w-3.5 h-3.5 text-blue-300" />
                            <span>Faculty Portal</span>
                        </div>

                        <div className="w-12 h-12 rounded-xl bg-white/10 flex items-center justify-center text-white font-bold mb-3 border border-white/10">
                            <Bot className="w-7 h-7" />
                        </div>

                        <h1 className="text-xl font-extrabold tracking-tight">
                            Faculty Sign In
                        </h1>

                        <p className="text-xs text-blue-200 mt-1">
                            Manage your consultation slots, student appointments,
                            and resource approvals.
                        </p>
                    </div>

                    {/* Form Body */}
                    <div className="p-6">
                        <form onSubmit={handleLogin} className="space-y-4">

                            {/* Email */}
                            <div>
                                <label className="block text-xs font-bold text-slate-600 uppercase tracking-wider mb-1.5">
                                    Faculty Email / Staff ID
                                </label>

                                <div className="relative">
                                    <Mail className="w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400" />

                                    <input
                                        type="email"
                                        required
                                        value={email}
                                        onChange={(e) => setEmail(e.target.value)}
                                        placeholder="e.g. rajesh.sharma@mbm.ac.in"
                                        className="w-full pl-10 pr-4 py-2.5 bg-slate-50 border border-slate-200 rounded-xl text-sm text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-900/20 focus:border-blue-900 transition-all"
                                    />
                                </div>
                            </div>

                            {/* Password */}
                            <div>
                                <label className="block text-xs font-bold text-slate-600 uppercase tracking-wider mb-1.5">
                                    Password
                                </label>

                                <div className="relative">
                                    <Lock className="w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400" />

                                    <input
                                        type={showPassword ? 'text' : 'password'}
                                        required
                                        value={password}
                                        onChange={(e) => setPassword(e.target.value)}
                                        placeholder="••••••••••••"
                                        className="w-full pl-10 pr-10 py-2.5 bg-slate-50 border border-slate-200 rounded-xl text-sm text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-900/20 focus:border-blue-900 transition-all"
                                    />

                                    <button
                                        type="button"
                                        onClick={() => setShowPassword(!showPassword)}
                                        className="absolute right-3.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                                    >
                                        {showPassword ? (
                                            <EyeOff className="w-4 h-4" />
                                        ) : (
                                            <Eye className="w-4 h-4" />
                                        )}
                                    </button>
                                </div>
                            </div>

                            {/* Forgot Password */}
                            <div className="flex items-center justify-between text-xs pt-1">
                                <button
                                    type="button"
                                    onClick={() => setShowForgotModal(true)}
                                    className="text-blue-900 font-semibold hover:underline"
                                >
                                    Forgot password?
                                </button>
                            </div>

                            {/* Submit */}
                            <button
                                type="submit"
                                disabled={isLoading}
                                className="w-full mt-2 py-3 bg-blue-900 text-white rounded-xl hover:bg-blue-800 font-semibold text-sm flex items-center justify-center gap-2 shadow-sm transition-all disabled:opacity-70"
                            >
                                {isLoading ? (
                                    <div className="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin"></div>
                                ) : (
                                    <>
                                        <span>Sign In as Faculty</span>
                                        <ArrowRight className="w-4 h-4" />
                                    </>
                                )}
                            </button>

                        </form>

                        {/* Switch Role Link */}
                        <div className="mt-6 pt-6 border-t border-slate-200 text-center">
                            <p className="text-xs text-slate-500">
                                Are you a student?{' '}
                                <button
                                    type="button"
                                    onClick={() => window.location.href = '/login/student'}
                                    className="text-blue-900 font-bold hover:underline"
                                >
                                    Switch to Student Portal
                                </button>
                            </p>
                        </div>
                    </div>

                    {/* Footer Support Notice */}
                    <div className="p-4 bg-slate-50 border-t border-slate-200 text-xs text-slate-500 flex items-center gap-2">
                        <HelpCircle className="w-4 h-4 text-blue-900 shrink-0" />
                        <span>
                            Need a faculty account or cabin mapping updated?
                            Contact IT Cell.
                        </span>
                    </div>

                </div>
            </main>

            {/* Forgot Password Modal */}
            {showForgotModal && (
                <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4 z-50">
                    <div className="bg-white rounded-2xl p-6 max-w-sm w-full shadow-2xl space-y-4">

                        <h3 className="font-bold text-slate-900 text-base">
                            Reset Faculty Password
                        </h3>

                        <p className="text-xs text-slate-500 leading-relaxed">
                            Enter your official faculty email address to receive
                            password reset instructions from the university domain server.
                        </p>

                        <input
                            type="email"
                            placeholder="faculty@mbm.ac.in"
                            className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-900/20 focus:border-blue-900"
                        />

                        <div className="flex gap-2 pt-2">
                            <button
                                type="button"
                                onClick={() => setShowForgotModal(false)}
                                className="flex-1 py-2 bg-slate-100 text-slate-700 text-xs font-semibold rounded-lg hover:bg-slate-200 transition-colors"
                            >
                                Cancel
                            </button>

                            <button
                                type="button"
                                onClick={() => {
                                    alert('Reset instructions sent to your official email.');
                                    setShowForgotModal(false);
                                }}
                                className="flex-1 py-2 bg-blue-900 text-white text-xs font-semibold rounded-lg hover:bg-blue-800 transition-colors"
                            >
                                Send Link
                            </button>
                        </div>

                    </div>
                </div>
            )}

        </div>
    );
}
