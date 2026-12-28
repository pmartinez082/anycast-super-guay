
from app.clients.core_api import CoreAPIClient
from app.decision.reconciliation import BGPReconciler


class OrchestrationService:
    def __init__(self, core_client: CoreAPIClient):
        self.core_client = core_client

    def get_current_preferences(self) -> dict:
        response = self.core_client.get_bgp_preferences()
        preferences = response.get("preferences")

        if not isinstance(preferences, dict):
            raise ValueError("Core API returned invalid BGP preferences")

        return preferences

    def reconcile_bgp(
        self,
        desired: dict,
        current_preferences: dict,
        mode: str = "observation",
    ) -> dict:

        current = {"preferences": current_preferences}

        needs_update = BGPReconciler.needs_update(current, desired)

        if not needs_update:
            return {
                "status": "unchanged",
                "current": current_preferences,
                "desired": desired,
            }

        if mode != "active":
            return {
                "status": "dry-run",
                "message": "BGP update required but not applied",
                "current": current_preferences,
                "desired": desired,
            }

        # Aplicación real de las preferencias en FRR.
        apply_result = self.core_client.apply_preferences(
            bilbao=desired["bilbao"],
            donosti=desired["donosti"],
        )

        # Verificación posterior.
        verified_preferences = self.get_current_preferences()

        if not BGPReconciler.needs_update(
            {"preferences": verified_preferences},
            desired,
        ):
            return {
                "status": "applied",
                "current": current_preferences,
                "desired": desired,
                "verified": verified_preferences,
                "apply_result": apply_result,
            }

        return {
            "status": "verification_failed",
            "message": "Core API did not apply the requested BGP preferences",
            "current": current_preferences,
            "desired": desired,
            "verified": verified_preferences,
            "apply_result": apply_result,
        }
