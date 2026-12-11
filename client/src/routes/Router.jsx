
import { Routes, Route, Navigate, useNavigate, useLocation } from 'react-router-dom';
import { useState, useEffect, lazy, Suspense } from 'react';

import Login from '../pages/student/Login';
import FacultyLogin from '../pages/faculty/Login';
import LandingPage from '../pages/LandingPage';

const FacultyDashboardLayout = lazy(() => import('../pages/faculty/FacultyDashboardLayout'));
const DashboardLayout = lazy(() => import('../pages/student/DashboardLayout'));

// ==================== STUDENT STORAGE ====================
const getStudentFromStorage = () => {
    const userType = localStorage.getItem('user_type');
    const token = localStorage.getItem('access_token');

    if (userType !== 'student' || !token) {
        return null;
    }

    return {
        id: localStorage.getItem('user_id') || '',
        name: localStorage.getItem('user_name') || '',
        email: localStorage.getItem('user_email') || '',
        roll_no: localStorage.getItem('roll_no') || '',
        department: localStorage.getItem('department') || '',
        degree: localStorage.getItem('degree') || '',
        semester: localStorage.getItem('semester') || '',
    };
};

// ==================== FACULTY STORAGE ====================
const getFacultyFromStorage = () => {
    const userType = localStorage.getItem('user_type');
    const token = localStorage.getItem('access_token');

    if (userType !== 'faculty' || !token) {
        return null;
    }

    return {
        id: localStorage.getItem('user_id') || '',
        name: localStorage.getItem('user_name') || '',
    };
};

// ==================== ROUTER ====================
function Router() {
    const navigate = useNavigate();
    const location = useLocation();

    const [faculty, setFaculty] = useState(() => getFacultyFromStorage());
    const [student, setStudent] = useState(() => getStudentFromStorage());

    // Authentication checks directly from localStorage
    const isStudentAuthenticated =
        localStorage.getItem('access_token') &&
        localStorage.getItem('user_type') === 'student';

    const isFacultyAuthenticated =
        localStorage.getItem('access_token') &&
        localStorage.getItem('user_type') === 'faculty';

    // ==================== LOAD STUDENT PROFILE ====================
    useEffect(() => {
        const loadStudentProfile = async () => {
            const storedStudent = getStudentFromStorage();

            if (!storedStudent) {
                setStudent(null);
                return;
            }

            // Show cached student details immediately
            setStudent(storedStudent);

            const token = localStorage.getItem('access_token');

            if (!token) return;

            try {
                const response = await fetch(
                    'http://127.0.0.1:8000/api/student/profile',
                    {
                        method: 'GET',
                        headers: {
                            Authorization: `Bearer ${token}`,
                        },
                    }
                );

                if (!response.ok) {
                    throw new Error('Failed to fetch student profile');
                }

                const profile = await response.json();

                // Save profile details
                const studentId =
                    profile.id ??
                    profile._id ??
                    profile.user_id ??
                    '';

                const studentName = profile.name || '';
                const studentEmail = profile.email || '';
                const studentRoll =
                    profile.roll_no ||
                    profile.roll_number ||
                    '';

                const department = profile.department || '';
                const degree = profile.degree || '';
                const semester = profile.semester || '';

                localStorage.setItem('user_id', String(studentId));
                localStorage.setItem('user_name', studentName);
                localStorage.setItem('user_email', studentEmail);
                localStorage.setItem('roll_no', studentRoll);
                localStorage.setItem('department', department);
                localStorage.setItem('degree', degree);
                localStorage.setItem('semester', semester);

                // Update React state
                setStudent({
                    id: studentId,
                    name: studentName,
                    email: studentEmail,
                    roll_no: studentRoll,
                    department,
                    degree,
                    semester,
                });

            } catch (error) {
                console.error(
                    'Error loading student profile:',
                    error
                );
            }
        };

        loadStudentProfile();
    }, [location.pathname]);

    // ==================== FACULTY LOGIN ====================
    const handleFacultyLogin = (facultyData) => {
        setFaculty(facultyData);

        navigate('/faculty/dashboard', {
            replace: true,
        });
    };

    // ==================== STUDENT LOGOUT ====================
    const handleStudentLogout = () => {
        const keysToRemove = [
            'access_token',
            'user_type',
            'user_id',
            'user_name',
            'user_email',

            'roll_no',
            'roll_number',
            'rollNumber',
            'student_roll_number',
            'user_roll_number',

            'student_id',
            'student_name',
            'student_email',

            'department',
            'student_department',

            'degree',
            'semester',

            'year',
            'student_year',

            'course',
            'student_course',
        ];

        keysToRemove.forEach((key) => {
            localStorage.removeItem(key);
        });

        setStudent(null);

        navigate('/', {
            replace: true,
        });
    };

    // ==================== FACULTY LOGOUT ====================
    const handleFacultyLogout = () => {
        const keysToRemove = [
            'access_token',
            'user_type',
            'user_id',
            'user_name',
            'user_email',
        ];

        keysToRemove.forEach((key) => {
            localStorage.removeItem(key);
        });

        setFaculty(null);

        navigate('/', {
            replace: true,
        });
    };

    // ==================== ROUTES ====================
    return (
        <Suspense fallback={<div role="status" className="min-h-screen grid place-items-center text-blue-900 font-semibold">Loading your workspace…</div>}>
        <Routes>

            {/* ==================== LANDING PAGE ==================== */}
            <Route
                path="/"
                element={
                    isStudentAuthenticated ? (
                        <Navigate
                            to="/student/dashboard"
                            replace
                        />
                    ) : isFacultyAuthenticated ? (
                        <Navigate
                            to="/faculty/dashboard"
                            replace
                        />
                    ) : (
                        <LandingPage />
                    )
                }
            />

            {/* ==================== STUDENT LOGIN ==================== */}
            <Route
                path="/login/student"
                element={
                    isStudentAuthenticated ? (
                        <Navigate
                            to="/student/dashboard"
                            replace
                        />
                    ) : (
                        <Login />
                    )
                }
            />

            {/* ==================== FACULTY LOGIN ==================== */}
            <Route
                path="/login/faculty"
                element={
                    isFacultyAuthenticated ? (
                        <Navigate
                            to="/faculty/dashboard"
                            replace
                        />
                    ) : (
                        <FacultyLogin
                            onLoginSuccess={handleFacultyLogin}
                        />
                    )
                }
            />

            {/* ==================== FACULTY DASHBOARD ==================== */}
            <Route
                path="/faculty/dashboard"
                element={
                    isFacultyAuthenticated ? (
                        <FacultyDashboardLayout
                            faculty={faculty || getFacultyFromStorage()}
                            onLogout={handleFacultyLogout}
                        />
                    ) : (
                        <Navigate
                            to="/login/faculty"
                            replace
                        />
                    )
                }
            />

            {/* ==================== STUDENT DASHBOARD ==================== */}
            <Route
                path="/student/dashboard"
                element={
                    isStudentAuthenticated ? (
                        <DashboardLayout
                            student={student || getStudentFromStorage()}
                            onLogout={handleStudentLogout}
                        />
                    ) : (
                        <Navigate
                            to="/login/student"
                            replace
                        />
                    )
                }
            />

            {/* ==================== UNKNOWN ROUTES ==================== */}
            <Route
                path="*"
                element={
                    <Navigate
                        to="/"
                        replace
                    />
                }
            />

        </Routes>
        </Suspense>
    );
}

export default Router;
