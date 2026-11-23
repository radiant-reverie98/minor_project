import React, { useState } from 'react';

import Navbar from '../../components/student/Navbar';
import Sidebar from '../../components/student/Sidebar';
import AskBodhi from '../../components/student/AskBodhi';
import MeetingCenter from '../../components/student/MeetingCenter';
import Profile from '../../components/student/Profile';

export default function DashboardLayout({ student, onLogout }) {
  const [activeTab, setActiveTab] = useState('ask-bodhi');

  // Normalize student data from backend/localStorage
const studentInfo = {
  ...student,

  id: student?.id || student?._id || student?.user_id || '',

  name:
    student?.name ||
    student?.full_name ||
    student?.student_name ||
    student?.user_name ||
    'Student',

  roll_no:
    student?.roll_no ||
    student?.roll_number ||
    student?.rollNumber ||
    student?.student_roll_number ||
    '',

  roll_number:
    student?.roll_no ||
    student?.roll_number ||
    student?.rollNumber ||
    student?.student_roll_number ||
    '',

  email:
    student?.email ||
    student?.student_email ||
    student?.user_email ||
    '',

  department:
    student?.department ||
    student?.student_department ||
    student?.department_name ||
    '',

  degree:
    student?.degree ||
    student?.course ||
    student?.program ||
    '',

  course:
    student?.degree ||
    student?.course ||
    student?.program ||
    '',

  semester:
    student?.semester ||
    student?.year ||
    student?.student_year ||
    '',

  year:
    student?.semester ||
    student?.year ||
    student?.student_year ||
    '',

  phone:
    student?.phone ||
    student?.phone_number ||
    student?.mobile ||
    '',
};

  // Render selected screen
  const renderScreen = () => {
    switch (activeTab) {
      case 'ask-bodhi':
        return <AskBodhi />;

      case 'meeting-center':
        return <MeetingCenter />;

      case 'profile':
        return <Profile student={studentInfo} />;

      default:
        return <AskBodhi />;
    }
  };

  return (
    <div className="min-h-screen bg-slate-100 flex flex-col font-sans text-slate-800">

      {/* Navbar */}
      <Navbar
        student={studentInfo}
        onLogout={onLogout}
      />

      {/* Dashboard Layout */}
      <div className="flex-1 flex flex-col md:flex-row overflow-hidden max-w-7xl w-full mx-auto p-4 md:p-6 gap-6">

        {/* Sidebar */}
        <Sidebar
          activeTab={activeTab}
          setActiveTab={setActiveTab}
        />

        {/* Main Content */}
        <main className="flex-1 overflow-y-auto min-w-0">
          {renderScreen()}
        </main>

      </div>
    </div>
  );
}