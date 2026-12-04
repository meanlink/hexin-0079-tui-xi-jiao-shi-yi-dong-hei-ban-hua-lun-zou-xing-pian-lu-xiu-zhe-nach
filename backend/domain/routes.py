from fastapi import APIRouter

from domain import asset_routes, order_routes, sample_routes

router=APIRouter()
router.include_router(asset_routes.router)
router.include_router(order_routes.router)
router.include_router(sample_routes.router)
