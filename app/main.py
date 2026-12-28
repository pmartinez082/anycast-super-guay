
import json
import logging
import time
from pathlib import Path

import yaml

from app.collectors.kubernetes import KubernetesCollector
from app.decision.selector import PopSelector
from app.clients.core_api import CoreAPIClient
from app.services import OrchestrationService


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config" / "orchestrator.yaml"


def run_cycle(
    collector,
    selector,
    orchestration_service,
    mode,
):
    logging.info("Starting monitoring cycle")

    results = collector.collect_all()

    current_preferences = orchestration_service.get_current_preferences()

    decision = selector.select(results, current_preferences)

    if decision["local_preferences"] is None:
        bgp_reconciliation = {
            "status": "skipped",
            "message": "No valid BGP decision; preferences left unchanged",
        }
    else:
        bgp_reconciliation = orchestration_service.reconcile_bgp(
            decision["local_preferences"],
            current_preferences,
            mode=mode,
        )

    report = {
        "mode": mode,
        "clusters": [cluster.to_dict() for cluster in results],
        "current_bgp_preferences": current_preferences,
        "decision": decision,
        "bgp_reconciliation": bgp_reconciliation,
    }

    print(json.dumps(report, indent=4), flush=True)

    logging.info(
        "Selected PoP: %s",
        decision["selected_pop"] or "NONE",
    )
    logging.info("Decision: %s", decision["reason"])
    logging.info(
        "BGP reconciliation: %s",
        bgp_reconciliation["status"],
    )


def main():
    logging.info("Starting PoP Orchestrator")

    with open(CONFIG_PATH, "r", encoding="utf-8") as file:
        config = yaml.safe_load(file)

    orchestrator_config = config["orchestrator"]

    mode = orchestrator_config.get("mode", "observation")
    interval = orchestrator_config.get("interval_seconds", 10)

    if mode not in ("observation", "active"):
        raise ValueError(
            f"Unsupported orchestrator mode: {mode}"
        )

    if not isinstance(interval, (int, float)) or interval <= 0:
        raise ValueError("interval_seconds must be greater than zero")

    logging.info("Mode: %s", mode.upper())
    logging.info("Monitoring interval: %s seconds", interval)

    collector = KubernetesCollector(str(CONFIG_PATH))
    selector = PopSelector()

    core_config = config["core"]

    core_client = CoreAPIClient(
        base_url=core_config["api_url"],
        timeout=core_config.get("request_timeout_seconds", 10),
    )

    orchestration_service = OrchestrationService(core_client)

    cycle = 0

    try:
        while True:
            cycle += 1
            start_time = time.monotonic()

            logging.info("========== CYCLE %s ==========", cycle)

            try:
                run_cycle(
                    collector,
                    selector,
                    orchestration_service,
                    mode,
                )
            except Exception:
                logging.exception(
                    "Monitoring cycle %s failed; no further "
                    "BGP changes will be attempted in this cycle",
                    cycle,
                )

            elapsed = time.monotonic() - start_time
            sleep_time = max(0, interval - elapsed)

            logging.info(
                "Cycle %s finished in %.2f seconds. "
                "Next cycle in %.2f seconds",
                cycle,
                elapsed,
                sleep_time,
            )

            time.sleep(sleep_time)

    except KeyboardInterrupt:
        logging.info("PoP Orchestrator stopped by user")


if __name__ == "__main__":
    main()
