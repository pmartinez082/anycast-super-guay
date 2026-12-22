from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import re

import yaml

from kubernetes import client, config
from kubernetes.client.exceptions import ApiException

from app.models.cluster import ClusterStatus


def parse_cpu_millicores(quantity: str) -> float:
    """Convierte una cantidad de CPU de Kubernetes a millicores."""
    match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)(n|u|m)?", quantity)

    if not match:
        raise ValueError(f"Cantidad de CPU no válida: {quantity}")

    value = Decimal(match.group(1))
    suffix = match.group(2) or ""

    factors = {
        "": Decimal("1000"),
        "m": Decimal("1"),
        "u": Decimal("0.001"),
        "n": Decimal("0.000001"),
    }

    return float(value * factors[suffix])


def parse_memory_bytes(quantity: str) -> int:
    """Convierte una cantidad de memoria de Kubernetes a bytes."""
    match = re.fullmatch(
        r"([0-9]+(?:\.[0-9]+)?)(Ki|Mi|Gi|Ti|Pi|Ei|k|K|M|G|T|P|E)?",
        quantity,
    )

    if not match:
        raise ValueError(f"Cantidad de memoria no válida: {quantity}")

    value = Decimal(match.group(1))
    suffix = match.group(2) or ""

    factors = {
        "": 1,
        "k": 1000,
        "K": 1000,
        "M": 1000**2,
        "G": 1000**3,
        "T": 1000**4,
        "P": 1000**5,
        "E": 1000**6,
        "Ki": 1024,
        "Mi": 1024**2,
        "Gi": 1024**3,
        "Ti": 1024**4,
        "Pi": 1024**5,
        "Ei": 1024**6,
    }

    return int(value * factors[suffix])


class KubernetesCollector:

    def __init__(self, config_path: str):
        self.config_path = Path(config_path).expanduser()

        with self.config_path.open() as file:
            self.configuration = yaml.safe_load(file)

        self.clusters = self.configuration["clusters"]
        self.timeout = self.configuration["orchestrator"].get(
            "request_timeout_seconds", 10
        )

    def _create_client(self, cluster_config: dict) -> client.ApiClient:
        kubeconfig = Path(
            cluster_config["kubeconfig"]
        ).expanduser()

        if not kubeconfig.is_file():
            raise FileNotFoundError(
                f"No existe el kubeconfig: {kubeconfig}"
            )

        configuration = client.Configuration()

        config.load_kube_config(
            config_file=str(kubeconfig),
            context=cluster_config.get("context"),
            client_configuration=configuration,
        )

        return client.ApiClient(configuration=configuration)

    def _collect_metrics(
        self,
        api_client: client.ApiClient,
        namespace: str,
        node_list,
        status: ClusterStatus,
    ) -> None:
        """Recoge métricas de nodos y pods desde Metrics API."""

        custom_api = client.CustomObjectsApi(api_client)

        # Capacidad de CPU y memoria allocatable por nodo.
        node_capacity = {}

        for node in node_list.items:
            allocatable = node.status.allocatable or {}

            node_capacity[node.metadata.name] = {
                "cpu": parse_cpu_millicores(
                    allocatable.get("cpu", "0")
                ),
                "memory": parse_memory_bytes(
                    allocatable.get("memory", "0")
                ),
            }

        # Métricas de todos los nodos.
        node_response = custom_api.list_cluster_custom_object(
            group="metrics.k8s.io",
            version="v1beta1",
            plural="nodes",
            _request_timeout=self.timeout,
        )

        for item in node_response.get("items", []):
            name = item["metadata"]["name"]
            usage = item["usage"]

            cpu = parse_cpu_millicores(usage["cpu"])
            memory = parse_memory_bytes(usage["memory"])

            capacity = node_capacity.get(name, {})
            cpu_capacity = capacity.get("cpu", 0)
            memory_capacity = capacity.get("memory", 0)

            status.node_metrics.append({
                "name": name,
                "cpu_millicores": cpu,
                "cpu_capacity_millicores": cpu_capacity,
                "cpu_percent": (
                    round(cpu / cpu_capacity * 100, 2)
                    if cpu_capacity > 0 else None
                ),
                "memory_bytes": memory,
                "memory_capacity_bytes": memory_capacity,
                "memory_percent": (
                    round(memory / memory_capacity * 100, 2)
                    if memory_capacity > 0 else None
                ),
            })

        # Métricas de los pods del namespace configurado.
        pod_response = custom_api.list_namespaced_custom_object(
            group="metrics.k8s.io",
            version="v1beta1",
            namespace=namespace,
            plural="pods",
            _request_timeout=self.timeout,
        )

        for item in pod_response.get("items", []):
            containers = item.get("containers", [])

            cpu = sum(
                parse_cpu_millicores(container["usage"]["cpu"])
                for container in containers
            )

            memory = sum(
                parse_memory_bytes(container["usage"]["memory"])
                for container in containers
            )

            status.pod_metrics.append({
                "name": item["metadata"]["name"],
                "namespace": item["metadata"]["namespace"],
                "cpu_millicores": cpu,
                "memory_bytes": memory,
                "containers": len(containers),
            })

        status.metrics_available = True

    def collect_cluster(
        self,
        cluster_name: str,
        cluster_config: dict,
    ) -> ClusterStatus:

        status = ClusterStatus(name=cluster_name)

        try:
            api_client = self._create_client(cluster_config)

            with api_client:
                core_api = client.CoreV1Api(api_client)
                apps_api = client.AppsV1Api(api_client)

                namespace = cluster_config["namespace"]

                # Comprobar API y consultar nodos.
                node_list = core_api.list_node(
                    _request_timeout=self.timeout
                )

                status.api_reachable = True

                for node in node_list.items:
                    conditions = {
                        condition.type: condition.status
                        for condition in (node.status.conditions or [])
                    }

                    status.nodes.append({
                        "name": node.metadata.name,
                        "ready": conditions.get("Ready") == "True",
                        "conditions": conditions,
                    })

                # Consultar pods.
                pod_list = core_api.list_namespaced_pod(
                    namespace=namespace,
                    _request_timeout=self.timeout,
                )

                for pod in pod_list.items:
                    container_statuses = (
                        pod.status.container_statuses or []
                    )

                    status.pods.append({
                        "name": pod.metadata.name,
                        "phase": pod.status.phase,
                        "ready": (
                            bool(container_statuses)
                            and all(c.ready for c in container_statuses)
                        ),
                        "containers_ready": sum(
                            1 for c in container_statuses if c.ready
                        ),
                        "containers_total": len(container_statuses),
                    })

                # Consultar deployments.
                deployment_list = apps_api.list_namespaced_deployment(
                    namespace=namespace,
                    _request_timeout=self.timeout,
                )

                for deployment in deployment_list.items:
                    desired = deployment.spec.replicas or 0
                    available = (
                        deployment.status.available_replicas or 0
                    )

                    status.deployments.append({
                        "name": deployment.metadata.name,
                        "desired_replicas": desired,
                        "available_replicas": available,
                        "ready": desired > 0 and available >= desired,
                    })

                # Consultar services.
                service_list = core_api.list_namespaced_service(
                    namespace=namespace,
                    _request_timeout=self.timeout,
                )

                for service in service_list.items:
                    ingress = (
                        service.status.load_balancer.ingress
                        if service.status.load_balancer
                        else []
                    ) or []

                    status.services.append({
                        "name": service.metadata.name,
                        "type": service.spec.type,
                        "cluster_ip": service.spec.cluster_ip,
                        "load_balancer_ips": [
                            item.ip or item.hostname for item in ingress
                        ],
                    })

                status.collection_ok = True

                # Métricas: un fallo aquí no invalida el resto.
                try:
                    self._collect_metrics(
                        api_client,
                        namespace,
                        node_list,
                        status,
                    )
                except Exception as exc:
                    status.metrics_available = False
                    status.metrics_error = str(exc)

        except Exception as exc:
            status.error = str(exc)
            status.collection_ok = False

        return status

    def collect_all(self) -> list[ClusterStatus]:

        results = []

        with ThreadPoolExecutor(max_workers=len(self.clusters)) as executor:

            futures = {
                executor.submit(
                    self.collect_cluster,
                    name,
                    cluster_config,
                ): name
                for name, cluster_config in self.clusters.items()
            }

            for future in futures:
                results.append(future.result())

        return results
