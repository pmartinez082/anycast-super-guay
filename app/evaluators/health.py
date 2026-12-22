from app.models.cluster import ClusterStatus


class HealthEvaluator:

    def evaluate(self, cluster: ClusterStatus) -> ClusterStatus:
        reasons = []

        # 1. La recopilación y la API deben funcionar.
        if not cluster.collection_ok:
            reasons.append("Kubernetes data collection failed")

        if not cluster.api_reachable:
            reasons.append("Kubernetes API unavailable")

        # 2. Debe existir al menos un nodo y todos deben estar Ready.
        if not cluster.nodes:
            reasons.append("No Kubernetes nodes found")
        elif not all(node["ready"] for node in cluster.nodes):
            reasons.append("One or more Kubernetes nodes are NotReady")

        # 3. El deployment principal debe estar disponible.
        deployment = next(
            (
                item for item in cluster.deployments
                if item["name"] == "flask-bench"
            ),
            None,
        )

        if deployment is None:
            reasons.append("flask-bench deployment not found")
        elif not deployment["ready"]:
            reasons.append("flask-bench replicas are not fully available")

        # 4. El servicio debe anunciar la VIP esperada.
        service = next(
            (
                item for item in cluster.services
                if item["name"] == "flask-bench"
            ),
            None,
        )

        if service is None:
            reasons.append("flask-bench service not found")
        elif (
            service["type"] != "LoadBalancer"
            or "198.51.100.3" not in service["load_balancer_ips"]
        ):
            reasons.append("LoadBalancer service or VIP is not correct")

        cluster.health_reasons = reasons
        cluster.cluster_healthy = len(reasons) == 0

        # Por ahora, elegibilidad basada en salud de Kubernetes.
        cluster.pop_eligible = cluster.cluster_healthy

        return cluster