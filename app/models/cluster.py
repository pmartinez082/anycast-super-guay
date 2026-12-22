from dataclasses import dataclass, field
from typing import Any


@dataclass
class ClusterStatus:
    name: str

    # Recopilación de datos
    collection_ok: bool = False
    api_reachable: bool = False

    # Evaluación de salud
    cluster_healthy: bool = False
    pop_eligible: bool = False

    # Estado de Kubernetes
    nodes: list[dict[str, Any]] = field(default_factory=list)
    pods: list[dict[str, Any]] = field(default_factory=list)
    deployments: list[dict[str, Any]] = field(default_factory=list)
    services: list[dict[str, Any]] = field(default_factory=list)

    # Métricas de Kubernetes
    node_metrics: list[dict[str, Any]] = field(default_factory=list)
    pod_metrics: list[dict[str, Any]] = field(default_factory=list)
    metrics_available: bool = False
    metrics_error: str | None = None

    error: str | None = None
    health_reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "collection_ok": self.collection_ok,
            "api_reachable": self.api_reachable,
            "cluster_healthy": self.cluster_healthy,
            "pop_eligible": self.pop_eligible,
            "nodes": self.nodes,
            "pods": self.pods,
            "deployments": self.deployments,
            "services": self.services,
            "node_metrics": self.node_metrics,
            "pod_metrics": self.pod_metrics,
            "metrics_available": self.metrics_available,
            "metrics_error": self.metrics_error,
            "error": self.error,
            "health_reasons": self.health_reasons,
        }
