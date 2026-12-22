class PopSelector:

    DEFAULT_PREFERENCES = {
        "bilbao": 200,
        "donosti": 100,
    }

    def select(self, clusters):
        by_name = {cluster.name: cluster for cluster in clusters}

        bilbao = by_name.get("bilbao")
        donosti = by_name.get("donosti")

        bilbao_healthy = bool(bilbao and bilbao.pop_eligible)
        donosti_healthy = bool(donosti and donosti.pop_eligible)

        if bilbao_healthy:
            selected_pop = "bilbao"
            reason = "Bilbao is healthy and has priority"

        elif donosti_healthy:
            selected_pop = "donosti"
            reason = "Bilbao unavailable; Donosti is healthy"

        else:
            selected_pop = None
            reason = "No eligible PoP available"

        # No modificar BGP si ninguno puede recibir tráfico.
        if selected_pop is None:
            preferences = None

        elif selected_pop == "bilbao":
            preferences = {
                "bilbao": 200,
                "donosti": 100,
            }

        else:
            preferences = {
                "bilbao": 100,
                "donosti": 200,
            }

        return {
            "selected_pop": selected_pop,
            "reason": reason,
            "local_preferences": preferences,
        }