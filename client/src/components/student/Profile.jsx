import React from 'react';
import { User, Mail, GraduationCap, Hash, Building2 } from 'lucide-react';

export default function Profile({ student }) {
  const studentName =
    student?.name ||
    student?.full_name ||
    student?.student_name ||
    student?.user_name ||
    'Student';

  const rollNumber =
    student?.roll_no ||
    student?.roll_number ||
    student?.rollNo ||
    student?.student_roll_number ||
    'N/A';

  const email =
    student?.email ||
    student?.email_id ||
    student?.student_email ||
    'N/A';

  const department =
    student?.department ||
    student?.department_name ||
    'N/A';

  const course =
    student?.course ||
    student?.program ||
    student?.degree ||
    'N/A';

  const year =
    student?.year ||
    student?.semester ||
    student?.academic_year ||
    'N/A';

  const initials = studentName
    .split(' ')
    .filter(Boolean)
    .map((word) => word.charAt(0))
    .join('')
    .slice(0, 2)
    .toUpperCase();

  return (
    <div className="max-w-4xl mx-auto p-6">
      {/* Profile Header */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 mb-6">
        <div className="flex flex-col sm:flex-row items-center gap-5">
          <div className="w-24 h-24 rounded-full bg-blue-100 text-blue-900 flex items-center justify-center text-3xl font-bold border-4 border-white shadow-md">
            {initials || <User className="w-10 h-10" />}
          </div>

          <div className="text-center sm:text-left">
            <h1 className="text-2xl font-bold text-slate-900">
              {studentName}
            </h1>

            <p className="text-slate-500 mt-1">
              Student Profile
            </p>

            <div className="mt-3 inline-flex items-center gap-2 bg-blue-50 text-blue-800 px-3 py-1.5 rounded-full text-sm font-medium">
              <Hash className="w-4 h-4" />
              Roll No: {rollNumber}
            </div>
          </div>
        </div>
      </div>

      {/* Student Information */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-6 py-5 border-b border-slate-200">
          <h2 className="text-lg font-semibold text-slate-900">
            Personal Information
          </h2>
          <p className="text-sm text-slate-500 mt-1">
            Your student account details
          </p>
        </div>

        <div className="p-6 grid grid-cols-1 md:grid-cols-2 gap-6">

          {/* Name */}
          <div className="flex items-start gap-4">
            <div className="p-3 rounded-xl bg-blue-50 text-blue-700">
              <User className="w-5 h-5" />
            </div>

            <div>
              <p className="text-xs font-medium text-slate-500 uppercase tracking-wide">
                Full Name
              </p>
              <p className="text-sm font-semibold text-slate-900 mt-1">
                {studentName}
              </p>
            </div>
          </div>

          {/* Roll Number */}
          <div className="flex items-start gap-4">
            <div className="p-3 rounded-xl bg-purple-50 text-purple-700">
              <Hash className="w-5 h-5" />
            </div>

            <div>
              <p className="text-xs font-medium text-slate-500 uppercase tracking-wide">
                Roll Number
              </p>
              <p className="text-sm font-semibold text-slate-900 mt-1">
                {rollNumber}
              </p>
            </div>
          </div>

          {/* Email */}
          <div className="flex items-start gap-4">
            <div className="p-3 rounded-xl bg-green-50 text-green-700">
              <Mail className="w-5 h-5" />
            </div>

            <div>
              <p className="text-xs font-medium text-slate-500 uppercase tracking-wide">
                Email Address
              </p>
              <p className="text-sm font-semibold text-slate-900 mt-1 break-all">
                {email}
              </p>
            </div>
          </div>

          {/* Department */}
          <div className="flex items-start gap-4">
            <div className="p-3 rounded-xl bg-orange-50 text-orange-700">
              <Building2 className="w-5 h-5" />
            </div>

            <div>
              <p className="text-xs font-medium text-slate-500 uppercase tracking-wide">
                Department
              </p>
              <p className="text-sm font-semibold text-slate-900 mt-1">
                {department}
              </p>
            </div>
          </div>

          {/* Course */}
          <div className="flex items-start gap-4">
            <div className="p-3 rounded-xl bg-indigo-50 text-indigo-700">
              <GraduationCap className="w-5 h-5" />
            </div>

            <div>
              <p className="text-xs font-medium text-slate-500 uppercase tracking-wide">
                Course / Program
              </p>
              <p className="text-sm font-semibold text-slate-900 mt-1">
                {course}
              </p>
            </div>
          </div>

          {/* Year */}
          <div className="flex items-start gap-4">
            <div className="p-3 rounded-xl bg-pink-50 text-pink-700">
              <GraduationCap className="w-5 h-5" />
            </div>

            <div>
              <p className="text-xs font-medium text-slate-500 uppercase tracking-wide">
                Semester
              </p>
              <p className="text-sm font-semibold text-slate-900 mt-1">
                {year}
              </p>
            </div>
          </div>

        </div>
      </div>
    </div>
  );
}