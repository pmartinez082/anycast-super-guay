import yaml
import time
from pathlib import Path

from metrics.cpu_collector import get_pop_cpu
from decision.decision_engine import DecisionEngine


# Cargar configuración
with open("config/pops.yaml", "r") as file:
    config = yaml.safe_load(file)

pops = config["pops"]
policy = config["policy"]

# Inicializar motor de decisiones
engine = DecisionEngine(
    high_threshold=policy["cpu_high_threshold"],
    low_threshold=policy["cpu_low_threshold"],
    consecutive_samples=policy["consecutive_samples"]
)

interval = policy["monitoring_interval"]

print("================================")
print("       MULTI-POP ORCHESTRATOR")
print("================================")

try:
    while True:

        cpu_values = {}

        print("\n--- MONITORIZACIÓN CPU ---")

        for pop, settings in pops.items():

            kubeconfig = str(
                Path(settings["kubeconfig"]).expanduser()
            )

            try:
                cpu = get_pop_cpu(kubeconfig)
                cpu_values[pop] = cpu

                print(f"{pop.upper()}: {cpu}%")

            except Exception as e:
                print(f"ERROR en {pop}: {e}")

        # Solo tomar decisiones si tenemos datos de todos los PoPs
        if len(cpu_values) == len(pops):

            print("\n--- DECISION ENGINE ---")

            recommendation = engine.evaluate(cpu_values)

            print(recommendation)

        else:
            print("\nDECISIÓN OMITIDA: faltan métricas de algún PoP.")

        print(f"\nSiguiente medición en {interval} segundos.")

        time.sleep(interval)

except KeyboardInterrupt:
    print("\nOrquestador detenido.")


from fastapi import FastAPI

app = FastAPI(title="PoP Network Controller")


# Estado inicial de las preferencias BGP
bgp_preferences = {
    "bilbao": 200,
    "donosti": 100
}


@app.get("/")
def home():
    return {
        "status": "Network Controller running"
    }


@app.get("/bgp/preferences")
def get_preferences():
    return bgp_preferences


@app.post("/bgp/preferences/{pop}/{preference}")
def set_preference(pop: str, preference: int):

    if pop not in bgp_preferences:
        return {"error": "PoP desconocido"}

    bgp_preferences[pop] = preference

    return {
        "pop": pop,
        "local_preference": preference,
        "status": "simulado"
    }
