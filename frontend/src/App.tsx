import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth/AuthContext'
import { RequireAuth, RequireRole } from './auth/guards'
import { Layout } from './components/Layout'
import {
  canApproveQuotation,
  canAssign,
  canManageProducts,
  canManageTerms,
  canManageUsers,
  canReadEnquiries,
  canReviewSor,
  canWriteEnquiry,
  canWriteQuotation,
  homePath,
} from './lib/role'
import { LoginPage } from './pages/LoginPage'
import { AssignmentsPage } from './pages/enquiries/AssignmentsPage'
import { EnquiryCreatePage } from './pages/enquiries/EnquiryCreatePage'
import { EnquiryDetailPage } from './pages/enquiries/EnquiryDetailPage'
import { EnquiryListPage } from './pages/enquiries/EnquiryListPage'
import { OrdersPage } from './pages/orders/OrdersPage'
import { ProductFormPage } from './pages/products/ProductFormPage'
import { ProductImportPage } from './pages/products/ProductImportPage'
import { MasterTermsPage } from './pages/admin/MasterTermsPage'
import { SubjectTemplatesPage } from './pages/admin/SubjectTemplatesPage'
import { TermOptionsPage } from './pages/admin/TermOptionsPage'
import { UsersPage } from './pages/admin/UsersPage'
import { ProfilePage } from './pages/ProfilePage'
import { ProductListPage } from './pages/products/ProductListPage'
import { ModelAccessoriesPage } from './pages/products/ModelAccessoriesPage'
import { AccessoryFormPage } from './pages/accessories/AccessoryFormPage'
import { AccessoryImportPage } from './pages/accessories/AccessoryImportPage'
import { AccessoryListPage } from './pages/accessories/AccessoryListPage'
import { KitFormPage } from './pages/kits/KitFormPage'
import { KitListPage } from './pages/kits/KitListPage'
import { ApprovalsPage } from './pages/quotations/ApprovalsPage'
import { QuotationCreatePage } from './pages/quotations/QuotationCreatePage'
import { QuotationDetailPage } from './pages/quotations/QuotationDetailPage'
import { QuotationEditPage } from './pages/quotations/QuotationEditPage'
import { DeliveriesPage } from './pages/store/DeliveriesPage'
import { SorDetailPage } from './pages/store/SorDetailPage'
import { SorQueuePage } from './pages/store/SorQueuePage'

function Home() {
  const { user } = useAuth()
  return <Navigate to={homePath(user?.role)} replace />
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        element={
          <RequireAuth>
            <Layout />
          </RequireAuth>
        }
      >
        <Route index element={<Home />} />

        <Route path="enquiries" element={<RequireRole allow={canReadEnquiries}><EnquiryListPage /></RequireRole>} />
        <Route path="enquiries/new" element={<RequireRole allow={canWriteEnquiry}><EnquiryCreatePage /></RequireRole>} />
        <Route path="enquiries/:id" element={<RequireRole allow={canReadEnquiries}><EnquiryDetailPage /></RequireRole>} />
        <Route path="assignments" element={<RequireRole allow={canAssign}><AssignmentsPage /></RequireRole>} />

        <Route path="quotations/new" element={<RequireRole allow={canWriteQuotation}><QuotationCreatePage /></RequireRole>} />
        <Route path="quotations/:id/edit" element={<RequireRole allow={canWriteQuotation}><QuotationEditPage /></RequireRole>} />
        <Route path="quotations/:id" element={<RequireRole allow={canReadEnquiries}><QuotationDetailPage /></RequireRole>} />
        <Route path="approvals" element={<RequireRole allow={canApproveQuotation}><ApprovalsPage /></RequireRole>} />

        <Route path="orders" element={<RequireRole allow={canReadEnquiries}><OrdersPage /></RequireRole>} />
        <Route path="sor/:id" element={<SorDetailPage />} />

        <Route path="store/sor" element={<RequireRole allow={canReviewSor}><SorQueuePage /></RequireRole>} />
        <Route path="store/sor/:id" element={<RequireRole allow={canReviewSor}><SorDetailPage /></RequireRole>} />
        <Route path="store/deliveries" element={<RequireRole allow={canReviewSor}><DeliveriesPage /></RequireRole>} />

        <Route path="products" element={<RequireRole allow={canManageProducts}><ProductListPage /></RequireRole>} />
        <Route path="products/new" element={<RequireRole allow={canManageProducts}><ProductFormPage /></RequireRole>} />
        <Route path="products/import" element={<RequireRole allow={canManageProducts}><ProductImportPage /></RequireRole>} />
        <Route path="products/:id/edit" element={<RequireRole allow={canManageProducts}><ProductFormPage /></RequireRole>} />
        <Route path="products/:id/accessories" element={<RequireRole allow={canManageProducts}><ModelAccessoriesPage /></RequireRole>} />
        <Route path="accessories" element={<RequireRole allow={canManageProducts}><AccessoryListPage /></RequireRole>} />
        <Route path="accessories/new" element={<RequireRole allow={canManageProducts}><AccessoryFormPage /></RequireRole>} />
        <Route path="accessories/import" element={<RequireRole allow={canManageProducts}><AccessoryImportPage /></RequireRole>} />
        <Route path="accessories/:id/edit" element={<RequireRole allow={canManageProducts}><AccessoryFormPage /></RequireRole>} />
        <Route path="kits" element={<RequireRole allow={canManageProducts}><KitListPage /></RequireRole>} />
        <Route path="kits/new" element={<RequireRole allow={canManageProducts}><KitFormPage /></RequireRole>} />
        <Route path="kits/:id/edit" element={<RequireRole allow={canManageProducts}><KitFormPage /></RequireRole>} />
        <Route path="admin/terms" element={<RequireRole allow={canManageTerms}><MasterTermsPage /></RequireRole>} />
        <Route path="admin/term-options" element={<RequireRole allow={canManageTerms}><TermOptionsPage /></RequireRole>} />
        <Route path="admin/subjects" element={<RequireRole allow={canManageTerms}><SubjectTemplatesPage /></RequireRole>} />
        <Route path="admin/users" element={<RequireRole allow={canManageUsers}><UsersPage /></RequireRole>} />
        <Route path="profile" element={<ProfilePage />} />

        <Route path="*" element={<Home />} />
      </Route>
    </Routes>
  )
}
