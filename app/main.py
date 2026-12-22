
import json
import logging
from pathlib import Path

import yaml

from app.collectors.kubernetes import KubernetesCollector
from app.evaluators.health import HealthEvaluator
from app.decision.selector import PopSelector
from app.clients.core_api import CoreAPIClient
from app.services import OrchestrationService


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config" / "orchestrator.yaml"


def main():

    logging.info("Starting PoP Orchestrator")
    logging.info("Mode: OBSERVATION")

    # 1. Cargar configuración.
    with open(CONFIG_PATH, "r", encoding="utf-8") as file:
        config = yaml.safe_load(file)

    core_config = config["core"]

    # 2. Inicializar componentes.
    collector = KubernetesCollector(str(CONFIG_PATH))
    evaluator = HealthEvaluator()
    selector = PopSelector()

    core_client = CoreAPIClient(
        base_url=core_config["api_url"],
        timeout=core_config.get("request_timeout_seconds", 10),
    )

    orchestration_service = OrchestrationService(core_client)

    # 3. Recopilar información de Kubernetes.
    results = collector.collect_all()

    # 4. Evaluar salud de los clústeres.
    results = [
        evaluator.evaluate(cluster)
        for cluster in results
    ]

    # 5. Seleccionar PoP preferido.
    decision = selector.select(results)

    # 6. Reconciliar preferencias BGP en modo dry-run.
    bgp_reconciliation = {
        "status": "skipped",
        "message": "No eligible PoP available",
    }

    if decision["local_preferences"] is not None:
        try:
            bgp_reconciliation = (
                orchestration_service.reconcile_bgp(
                    decision["local_preferences"]
                )
            )
        except Exception as error:
            logging.exception("Core API reconciliation failed")

            bgp_reconciliation = {
                "status": "error",
                "message": str(error),
            }

    # 7. Construir informe.
    report = {
        "mode": "observation",
        "clusters": [
            cluster.to_dict()
            for cluster in results
        ],
        "decision": decision,
        "bgp_reconciliation": bgp_reconciliation,
    }

    print(json.dumps(report, indent=4))

    # 8. Registrar resultados.
    for cluster in results:
        if cluster.pop_eligible:
            logging.info(
                "%s: HEALTHY - eligible for traffic",
                cluster.name.upper(),
            )
        else:
            logging.warning(
                "%s: UNHEALTHY - %s",
                cluster.name.upper(),
                ", ".join(cluster.health_reasons),
            )

    logging.info(
        "Selected PoP: %s",
        decision["selected_pop"] or "NONE",
    )

    logging.info("Decision: %s", decision["reason"])

    logging.info(
        "BGP reconciliation: %s",
        bgp_reconciliation["status"],
    )


if __name__ == "__main__":
    main()
