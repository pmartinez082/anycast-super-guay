
import requests
import psutil
import time
import csv
import threading
import statistics
import matplotlib.pyplot as plt

from concurrent.futures import (
    ThreadPoolExecutor, wait, FIRST_COMPLETED
)

# ==========================================
# CONFIGURACION
# ==========================================

SERVER = "http://198.51.100.3"

IT1 = 52250
IT2 = 50000

# Escalado progresivo de carga
CONCURRENCY_LEVELS = [1, 2, 4, 8, 16, 32, 64, 128, 256]

# Duracion de cada nivel
TEST_DURATION = 30

TIMEOUT = 10

SAMPLE_INTERVAL = 0.5

# Parar si la tasa de errores supera este porcentaje
MAX_ERROR_RATE = 50

# ==========================================
# PETICION HTTP
# ==========================================

def send_request():

    start = time.perf_counter()

    try:
        response = requests.get(
            SERVER + "/",
            params={"it1": IT1, "it2": IT2},
            timeout=TIMEOUT
        )

        return {
            "success": response.status_code == 200,
            "latency": time.perf_counter() - start,
            "status": response.status_code
        }

    except requests.RequestException:
        return {
            "success": False,
            "latency": time.perf_counter() - start,
            "status": "ERROR"
        }


# ==========================================
# MONITORIZACION CPU DEL CLIENTE
# ==========================================

class CPUMonitor:

    def __init__(self):
        self.running = False
        self.samples = []

    def start(self):
        self.samples = []
        self.running = True
        psutil.cpu_percent(interval=None)

        self.thread = threading.Thread(target=self.monitor)
        self.thread.start()

    def monitor(self):

        while self.running:
            cpu = psutil.cpu_percent(interval=None)

            self.samples.append(cpu)

            time.sleep(SAMPLE_INTERVAL)

    def stop(self):
        self.running = False
        self.thread.join()

        if self.samples:
            return statistics.mean(self.samples), max(self.samples)

        return 0, 0


# ==========================================
# STRESS TEST
# ==========================================

def run_test(concurrency):

    print("\n" + "=" * 55)
    print(f"INICIANDO: {concurrency} PETICIONES CONCURRENTES")
    print("=" * 55)

    monitor = CPUMonitor()
    monitor.start()

    results = []

    executor = ThreadPoolExecutor(max_workers=concurrency)

    pending = set()

    start = time.perf_counter()
    deadline = start + TEST_DURATION

    total_requests = 0
    stopped_early = False

    try:

        # Mantener trabajadores ocupados durante la prueba
        while time.perf_counter() < deadline:

            # Rellenar el conjunto de peticiones pendientes
            while (
                len(pending) < concurrency * 2
                and time.perf_counter() < deadline
            ):
                pending.add(executor.submit(send_request))
                total_requests += 1

            completed, pending = wait(
                pending,
                timeout=0.1,
                return_when=FIRST_COMPLETED
            )

            for future in completed:
                results.append(future.result())

            # Comprobar tasa de errores
            if len(results) >= 20:

                errors = sum(not r["success"] for r in results)

                error_rate = errors / len(results) * 100

                if error_rate >= MAX_ERROR_RATE:
                    print("DEMASIADOS ERRORES. Parando este nivel.")
                    stopped_early = True
                    break

    except KeyboardInterrupt:
        print("Interrupcion manual.")
        stopped_early = True

    finally:

        executor.shutdown(wait=False, cancel_futures=True)

        # No esperar indefinidamente a peticiones bloqueadas
        for future in pending:
            if future.done():
                try:
                    results.append(future.result())
                except Exception:
                    pass

        cpu_avg, cpu_max = monitor.stop()

    duration = time.perf_counter() - start

    successful = sum(r["success"] for r in results)
    failed = len(results) - successful

    latencies = [
        r["latency"] for r in results
    ]

    avg_latency = (
        statistics.mean(latencies) if latencies else 0
    )

    p95_latency = (
        sorted(latencies)[int((len(latencies)-1) * 0.95)]
        if latencies else 0
    )

    rps = successful / duration if duration > 0 else 0

    result = {
        "concurrency": concurrency,
        "requests_submitted": total_requests,
        "completed": len(results),
        "successful": successful,
        "failed": failed,
        "duration": duration,
        "rps": rps,
        "latency_avg": avg_latency,
        "latency_p95": p95_latency,
        "client_cpu_avg": cpu_avg,
        "client_cpu_max": cpu_max,
        "stopped_early": stopped_early
    }

    print(f"Completadas: {len(results)}")
    print(f"Correctas: {successful}")
    print(f"Errores: {failed}")
    print(f"RPS: {rps:.2f}")
    print(f"Latencia media: {avg_latency:.3f} s")
    print(f"Latencia P95: {p95_latency:.3f} s")
    print(f"CPU cliente: {cpu_avg:.2f}%")

    return result


# ==========================================
# EXPERIMENTO
# ==========================================

def main():

    results = []

    print("\nFLASK BENCH - STRESS TEST")
    print(f"Servidor: {SERVER}")
    print(f"it1: {IT1} | it2: {IT2}")
    print(f"Duracion por nivel: {TEST_DURATION}s")

    try:
        response = requests.get(SERVER, timeout=5)
        print(f"Servidor disponible: HTTP {response.status_code}")

    except requests.RequestException as e:
        print(f"No se puede conectar: {e}")
        return

    for concurrency in CONCURRENCY_LEVELS:

        try:
            result = run_test(concurrency)
            results.append(result)

            # Guardar resultados progresivamente
            with open("stress_results.csv", "w", newline="") as f:

                writer = csv.DictWriter(
                    f,
                    fieldnames=results[0].keys()
                )

                writer.writeheader()
                writer.writerows(results)

            # Parar si se alcanza un nivel de errores elevado
            if result["stopped_early"]:
                print("\nPrueba detenida por exceso de errores.")
                break

            # Pausa entre niveles para permitir recuperacion
            print("\nEsperando 15 segundos para recuperacion...")
            time.sleep(15)

        except KeyboardInterrupt:
            print("\nPrueba interrumpida manualmente.")
            break

    if not results:
        return

    # ======================================
    # GRAFICAS
    # ======================================

    x = [r["concurrency"] for r in results]

    plt.figure()
    plt.plot(x, [r["rps"] for r in results], marker="o")
    plt.xlabel("Concurrencia")
    plt.ylabel("Requests/second")
    plt.title("Throughput")
    plt.grid()
    plt.savefig("stress_rps.png")

    plt.figure()
    plt.plot(
        x,
        [r["latency_avg"] for r in results],
        marker="o",
        label="Media"
    )
    plt.plot(
        x,
        [r["latency_p95"] for r in results],
        marker="s",
        label="P95"
    )
    plt.xlabel("Concurrencia")
    plt.ylabel("Latencia (s)")
    plt.title("Latencia")
    plt.legend()
    plt.grid()
    plt.savefig("stress_latency.png")

    plt.figure()
    plt.plot(x, [r["failed"] for r in results], marker="o")
    plt.xlabel("Concurrencia")
    plt.ylabel("Peticiones fallidas")
    plt.title("Errores HTTP")
    plt.grid()
    plt.savefig("stress_errors.png")

    plt.show()

    print("\nEXPERIMENTO FINALIZADO")
    print("Resultados guardados en stress_results.csv")


if __name__ == "__main__":
    main()
