"""API v1 router aggregating all Phase 1, Phase 2, Phase 3, and Phase 4 endpoint modules."""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    accounts,
    alerts,
    analytics,
    auth,
    beneficiaries,
    cards,
    cases,
    correlation,
    customers,
    dashboard,
    detection,
    devices,
    fraud_rules,
    handovers,
    health,
    login_events,
    operations,
    reports,
    risk,
    transactions,
    users,
)

api_v1_router = APIRouter()

api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(users.router)
api_v1_router.include_router(customers.router)
api_v1_router.include_router(accounts.router)
api_v1_router.include_router(cards.router)
api_v1_router.include_router(devices.router)
api_v1_router.include_router(transactions.router)
api_v1_router.include_router(login_events.router)
api_v1_router.include_router(beneficiaries.router)
api_v1_router.include_router(fraud_rules.router)
api_v1_router.include_router(detection.router)
api_v1_router.include_router(risk.router)
api_v1_router.include_router(correlation.router)
api_v1_router.include_router(alerts.router)
api_v1_router.include_router(cases.router)
api_v1_router.include_router(dashboard.router)
api_v1_router.include_router(analytics.router)
api_v1_router.include_router(operations.router)
api_v1_router.include_router(reports.router)
api_v1_router.include_router(handovers.router)
