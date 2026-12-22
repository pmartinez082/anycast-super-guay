class BGPReconciler:

    @staticmethod
    def needs_update(current: dict, desired: dict) -> bool:
        current_prefs = current.get("preferences", {})

        return (
            current_prefs.get("bilbao") != desired.get("bilbao")
            or current_prefs.get("donosti") != desired.get("donosti")
        )
