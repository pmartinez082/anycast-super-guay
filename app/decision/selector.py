
import math


class PopSelector:
    DEFAULT_PREFERENCES = {
        "bilbao": 200,
        "donosti": 100,
    }
    CPU_THRESHOLD = 5.0

    @staticmethod
    def _get_average_cpu(cluster):
        """Calcula la media de CPU; exige métricas válidas para todos los nodos."""
        if cluster is None:
            return None

        node_metrics = getattr(cluster, "node_metrics", None)

        if not isinstance(node_metrics, list) or not node_metrics:
            return None

        cpu_values = []

        for node in node_metrics:
            if not isinstance(node, dict):
                return None

            value = node.get("cpu_percent")

            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value < 0
            ):
                return None

            cpu_values.append(float(value))

        return sum(cpu_values) / len(cpu_values)

    @staticmethod
    def _get_current_preferred_pop(current_preferences):
        if not isinstance(current_preferences, dict):
            return None

        bilbao = current_preferences.get("bilbao")
        donosti = current_preferences.get("donosti")

        if (
            isinstance(bilbao, bool)
            or isinstance(donosti, bool)
            or not isinstance(bilbao, (int, float))
            or not isinstance(donosti, (int, float))
        ):
            return None

        if bilbao == donosti:
            return None

        return "bilbao" if bilbao > donosti else "donosti"

    def select(self, clusters, current_preferences=None):
        by_name = {cluster.name: cluster for cluster in clusters}

        bilbao_cpu = self._get_average_cpu(by_name.get("bilbao"))
        donosti_cpu = self._get_average_cpu(by_name.get("donosti"))

        cpu_metrics = {
            "bilbao": bilbao_cpu,
            "donosti": donosti_cpu,
        }

        # Sin métricas completas no se toma ninguna decisión.
        if bilbao_cpu is None or donosti_cpu is None:
            return {
                "selected_pop": None,
                "reason": "Missing or invalid CPU metrics; keeping current BGP preferences",
                "local_preferences": None,
                "cpu_metrics": cpu_metrics,
                "cpu_difference": None,
            }

        difference = abs(bilbao_cpu - donosti_cpu)

        # Con una diferencia igual o superior al umbral, gana el PoP
        # con menor utilización de CPU.
        if difference >= self.CPU_THRESHOLD:
            selected_pop = (
                "bilbao" if bilbao_cpu < donosti_cpu else "donosti"
            )
            reason = (
                f"{selected_pop.capitalize()} selected because its average "
                f"CPU is lower by {difference:.2f} percentage points"
            )

        else:
            # Por debajo del umbral se conserva la preferencia real de Core.
            selected_pop = self._get_current_preferred_pop(
                current_preferences
            )

            if selected_pop is None:
                return {
                    "selected_pop": None,
                    "reason": (
                        "CPU difference is below threshold, but current "
                        "BGP preferences are missing, invalid or tied"
                    ),
                    "local_preferences": None,
                    "cpu_metrics": cpu_metrics,
                    "cpu_difference": difference,
                }

            reason = (
                f"CPU difference ({difference:.2f} pp) is below "
                f"the {self.CPU_THRESHOLD:.2f} pp threshold; "
                f"retaining current preference for {selected_pop.capitalize()}"
            )

        if selected_pop == "bilbao":
            preferences = {"bilbao": 200, "donosti": 100}
        else:
            preferences = {"bilbao": 100, "donosti": 200}

        return {
            "selected_pop": selected_pop,
            "reason": reason,
            "local_preferences": preferences,
            "cpu_metrics": cpu_metrics,
            "cpu_difference": difference,
        }
