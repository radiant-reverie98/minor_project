import React from 'react';
import { Bot, User, LogOut } from 'lucide-react';

export default function Navbar({ student, onLogout }) {
  // Student name
  const studentName =
    student?.name ||
    student?.full_name ||
    student?.student_name ||
    student?.user_name ||
    'Student';

  // Student roll number (SQL column: roll_no)
  const rollNumber =
    student?.roll_no ||
    student?.roll_number ||
    student?.rollNo ||
    student?.student_roll_number ||
    student?.studentRollNumber ||
    'N/A';

  // Student initials for avatar
  const initials = studentName
    .split(' ')
    .filter(Boolean)
    .map((word) => word.charAt(0))
    .join('')
    .slice(0, 2)
    .toUpperCase();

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
            M.B.M. University Portal
          </p>
        </div>
      </div>

      {/* Right Controls */}
      <div className="flex items-center gap-3">

        {/* Student Information */}
        <div className="flex items-center gap-3">

          {/* Name and Roll Number */}
          <div className="hidden sm:block text-right">
            <p className="text-sm font-semibold text-slate-800 leading-none">
              {studentName}
            </p>

            <p className="text-xs text-slate-500 mt-1">
              Roll No: {rollNumber}
            </p>
          </div>

          {/* Student Avatar */}
          <div className="w-9 h-9 rounded-full bg-blue-100 text-blue-900 flex items-center justify-center font-semibold text-sm border border-blue-200">
            {initials || <User className="w-4 h-4" />}
          </div>

          {/* Logout Button */}
          <button
            type="button"
            onClick={onLogout}
            title="Log Out"
            aria-label="Log Out"
            className="p-2 text-slate-500 hover:text-red-600 hover:bg-red-50 rounded-lg transition-colors ml-1 cursor-pointer"
          >
            <LogOut className="w-5 h-5" />
          </button>

        </div>
      </div>
    </header>
  );
}