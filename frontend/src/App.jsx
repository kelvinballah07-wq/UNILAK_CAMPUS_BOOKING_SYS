import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth'
import Layout from './components/Layout'
import Analytics from './pages/Analytics'
import Approvals from './pages/Approvals'
import Desk from './pages/Desk'
import ForgotPassword from './pages/ForgotPassword'
import Login from './pages/Login'
import ManageResources from './pages/ManageResources'
import MyBookings from './pages/MyBookings'
import Notifications from './pages/Notifications'
import Announcements from './pages/Announcements'
import Theses from './pages/Theses'
import ThesisDetail from './pages/ThesisDetail'
import ThesisReader from './pages/ThesisReader'
import AddThesis from './pages/AddThesis'
import Activate from './pages/Activate'
import ResetPassword from './pages/ResetPassword'
import ResourceCalendar from './pages/ResourceCalendar'
import Resources from './pages/Resources'
import Settings from './pages/Settings'
import Users from './pages/Users'
import VerifyEmail from './pages/VerifyEmail'

function RequireAuth({ children, staff, student }) {
  const { user, loading, isStaff } = useAuth()
  if (loading) return <div className="loading"><span className="spinner spinner-lg" /></div>
  if (!user) return <Navigate to="/login" replace />
  if (staff && !isStaff) return <Navigate to="/resources" replace />
  if (student && isStaff) return <Navigate to="/approvals" replace />
  return children
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      {/* Students no longer sign themselves up; old links land on the sign-in page */}
      <Route path="/register" element={<Navigate to="/login" replace />} />
      <Route path="/activate" element={<Activate />} />
      <Route path="/verify-email" element={<VerifyEmail />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route element={<RequireAuth><Layout /></RequireAuth>}>
        <Route path="/resources" element={<Resources />} />
        <Route path="/resources/:id" element={<ResourceCalendar />} />
        <Route path="/my-bookings" element={<RequireAuth student><MyBookings /></RequireAuth>} />
        <Route path="/notifications" element={<Notifications />} />
        <Route path="/announcements" element={<Announcements />} />
        <Route path="/theses" element={<Theses />} />
        <Route path="/theses/new" element={<RequireAuth staff><AddThesis /></RequireAuth>} />
        <Route path="/theses/:id" element={<ThesisDetail />} />
        <Route path="/theses/:id/read" element={<ThesisReader />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="/approvals" element={<RequireAuth staff><Approvals /></RequireAuth>} />
        <Route path="/desk" element={<RequireAuth staff><Desk /></RequireAuth>} />
        <Route path="/manage" element={<RequireAuth staff><ManageResources /></RequireAuth>} />
        <Route path="/analytics" element={<RequireAuth staff><Analytics /></RequireAuth>} />
        <Route path="/users" element={<RequireAuth staff><Users /></RequireAuth>} />
      </Route>
      <Route path="*" element={<Navigate to="/resources" replace />} />
    </Routes>
  )
}
