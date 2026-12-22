from app.clients.core_api import CoreAPIClient
from app.decision.reconciliation import BGPReconciler


class OrchestrationService:

    def __init__(self, core_client: CoreAPIClient):
        self.core_client = core_client

    def reconcile_bgp(self, desired: dict) -> dict:
        current = self.core_client.get_bgp_preferences()

        needs_update = BGPReconciler.needs_update(
            current,
            desired,
        )

        if not needs_update:
            return {
                "status": "unchanged",
                "current": current,
                "desired": desired,
            }

        return {
            "status": "dry-run",
            "message": "BGP update required but not applied",
            "current": current,
            "desired": desired,
        }
