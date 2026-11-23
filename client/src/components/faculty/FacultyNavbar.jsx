import React from 'react';
import { Bot, UserCheck, LogOut } from 'lucide-react';

export default function FacultyNavbar({ faculty, onLogout }) {
  return (
    <header className="h-16 bg-white border-b border-slate-200 sticky top-0 z-30 px-4 md:px-6 flex items-center justify-between">

      {/* Brand / Logo */}
      <div className="flex items-center gap-3">
        <div className="w-10 h-10 rounded-xl bg-blue-900 flex items-center justify-center text-white font-bold text-lg shadow-sm">
          <Bot className="w-6 h-6" />
        </div>

        <div>
          <span className="font-extrabold text-lg tracking-tight text-blue-950">
            FacultyConnect <span className="text-blue-600">AI</span>
          </span>

          <p className="text-[10px] text-slate-500 font-medium hidden sm:block">
            Faculty Portal & Resource Management
          </p>
        </div>
      </div>

      {/* Right Controls */}
      <div className="flex items-center gap-3">

        {/* Faculty User Info */}
        <div className="flex items-center gap-3">
          <div className="hidden sm:block text-right">
            <p className="text-sm font-semibold text-slate-800 leading-none">
              {faculty?.name || "Faculty Member"}
            </p>

            <p className="text-xs text-slate-500 mt-1">
              {faculty?.department || "Faculty Department"}
            </p>
          </div>

          {/* Avatar */}
          <div className="w-9 h-9 rounded-full bg-blue-900 text-white flex items-center justify-center font-semibold text-sm shadow-sm">
            {faculty?.name
              ? faculty.name.charAt(0).toUpperCase()
              : <UserCheck className="w-4 h-4" />
            }
          </div>

          {/* Logout */}
          <button
            onClick={onLogout}
            title="Log Out"
            className="p-2 text-slate-500 hover:text-red-600 hover:bg-red-50 rounded-lg transition-colors ml-1"
          >
            <LogOut className="w-5 h-5" />
          </button>
        </div>

      </div>
    </header>
  );
}