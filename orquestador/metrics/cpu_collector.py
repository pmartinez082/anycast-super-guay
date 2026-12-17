from pathlib import Path
from kubernetes import client, config

def get_pop_cpu(kubeconfig):
    print("Kubeconfig recibido:", repr(kubeconfig))

    kubeconfig = str(Path(kubeconfig).expanduser())

    print("Ruta expandida:", kubeconfig)
    print("¿Existe?:", Path(kubeconfig).is_file())



    configuration = client.Configuration()
    config.load_kube_config(
        config_file=kubeconfig,
        client_configuration=configuration
    )

    api_client = client.ApiClient(configuration)
    v1 = client.CoreV1Api(api_client)
    metrics_api = client.CustomObjectsApi(api_client)

    nodes = v1.list_node().items

    metrics = metrics_api.list_cluster_custom_object(
        group="metrics.k8s.io",
        version="v1beta1",
        plural="nodes"
    )

    total_capacity = 0
    total_usage = 0

    for node in nodes:

        capacity = node.status.capacity["cpu"]

        if capacity.endswith("m"):
            capacity = int(capacity[:-1])
        else:
            capacity = int(capacity) * 1000

        total_capacity += capacity

    for node in metrics["items"]:

        usage = node["usage"]["cpu"]

        if usage.endswith("n"):
            usage = int(usage[:-1]) / 1_000_000
        elif usage.endswith("u"):
            usage = int(usage[:-1]) / 1000
        elif usage.endswith("m"):
            usage = int(usage[:-1])
        else:
            usage = float(usage) * 1000

        total_usage += usage

    cpu_percent = (total_usage / total_capacity) * 100

    return round(cpu_percent, 2)
