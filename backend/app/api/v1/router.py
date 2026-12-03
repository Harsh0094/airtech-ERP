from fastapi import APIRouter

from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.customers import router as customers_router
from app.api.v1.endpoints.enquiries import router as enquiries_router
from app.api.v1.endpoints.quotations import router as quotations_router
from app.api.v1.endpoints.sales_orders import router as sales_orders_router
from app.api.v1.endpoints.activities import router as activities_router
from app.api.v1.endpoints.notifications import router as notifications_router
from app.api.v1.endpoints.dashboard import router as dashboard_router
from app.api.v1.endpoints.configuration import router as configuration_router
from app.api.v1.endpoints.reports import router as reports_router
from app.api.v1.endpoints.attachments import router as attachments_router
from app.api.v1.endpoints.products import router as products_router
from app.api.v1.endpoints.quotation_terms import router as quotation_terms_router
from app.api.v1.endpoints.accessories import router as accessories_router
from app.api.v1.endpoints.kits import router as kits_router


api_router = APIRouter()

api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(customers_router)
api_router.include_router(enquiries_router)
api_router.include_router(quotations_router)
api_router.include_router(sales_orders_router)
api_router.include_router(activities_router)
api_router.include_router(notifications_router)
api_router.include_router(dashboard_router)
api_router.include_router(configuration_router)
api_router.include_router(reports_router)
api_router.include_router(attachments_router)
api_router.include_router(products_router)
api_router.include_router(quotation_terms_router)
api_router.include_router(accessories_router)
api_router.include_router(kits_router)
