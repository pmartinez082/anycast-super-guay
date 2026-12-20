# ANYCAST SUPER GUAY

## Migración exclusiva de los clústeres Kubernetes

**Versión:** integrada\
**Alcance:** sustitución de los clústeres `kubeadm` por Canonical
Kubernetes gestionado por Juju.\
**Fuera del alcance:** migración o reconstrucción de Core, Edge Bilbao y
Edge Donosti.

------------------------------------------------------------------------

## 1. Objetivo y alcance

Esta guía describe la migración de los dos clústeres Kubernetes de la
maqueta GNS3 a máquinas gestionadas por MAAS y Canonical Kubernetes
mediante Juju.

**Solo se migran los clústeres Kubernetes.** Los tres routers permanecen
en sus máquinas actuales:

-   Core, AS111.
-   Edge Bilbao, AS222.
-   Edge Donosti, AS333.

Se conservan la topología de red, las interfaces y direcciones de los
routers, las redes de tránsito, FRR, las políticas BGP, WireGuard en los
Edge y el diseño Anycast. Los únicos cambios en los routers serán los
imprescindibles para sustituir los peers WireGuard de los antiguos nodos
Kubernetes por los nuevos nodos MAAS y, si cambia el direccionamiento
underlay, actualizar sus endpoints.

La fase de orquestación Python que modificará dinámicamente las
preferencias BGP queda fuera del alcance de esta migración. Se contempla
como ampliación posterior.

> **Advertencia:** los comandos y nombres de opciones de Juju deben
> contrastarse con el controlador, el modelo y la revisión real del
> charm instalados. No se presuponen opciones de configuración de `k8`
> que no hayan sido verificadas.

### 1.1. Componentes que se migran y que permanecen

  -----------------------------------------------------------------------
  Componente                          Acción
  ----------------------------------- -----------------------------------
  Kubernetes Bilbao instalado con     Sustituir por Canonical Kubernetes
  kubeadm                             gestionado por Juju

  Kubernetes Donosti instalado con    Sustituir por Canonical Kubernetes
  kubeadm                             gestionado por Juju

  Core                                Se conserva sin migración

  Edge Bilbao                         Se conserva sin migración

  Edge Donosti                        Se conserva sin migración

  FRR de Core y Edge                  Se conserva

  ASN 111, 222 y 333                  Se conservan

  Redes de tránsito                   Se conservan

  Políticas BGP y Local Preference    Se conservan

  WireGuard de los Edge               Se conserva; se actualizan los
                                      peers Kubernetes

  WireGuard de los antiguos nodos     Se sustituye por configuración
  kubeadm                             nueva en los nodos MAAS

  Orquestador Python                  Fuera del alcance
  -----------------------------------------------------------------------

## 2. Arquitectura objetivo

### 2.1: Componentes por PoP

Cada PoP tendrá un clúster Kubernetes de tres nodos: un controller (control plane) y dos workers. El controller será también el gateway WireGuard del PoP. Los workers no ejecutarán WireGuard.

| PoP | Modelo Juju | Control plane / gateway | Workers | Edge |
|---|---|---|---|---|
| Bilbao | `pop-bilbo` | `k8/0` — 1 nodo | 2 unidades/nodos `k8-worker` | Edge Bilbao, AS222 |
| Donosti | `pop-donosti` | `k8/0` — 1 nodo | 2 unidades/nodos `k8-worker` | Edge Donosti, AS333 |

Cada PoP mantiene su propio modelo Juju y su propio clúster Kubernetes. Los clústeres permanecen independientes.

> La correspondencia exacta entre aplicaciones, unidades Juju y máquinas MAAS debe verificarse con `juju status --relations` y `juju machines`. Los nombres `k8/0` y `k8-worker` describen la intención del despliegue, no garantizan por sí solos la colocación física. Hay que confirmar que el control plane está en la máquina elegida como gateway.

### 2.2: Plano de red y direccionamiento de referencia

Se conserva la LAN compartida de cada PoP y las redes de tránsito existentes. Cada clúster tendrá tres direcciones underlay: una para el controller y dos para los workers.

| Equipo/interfaz | Dirección de referencia |
|---|---:|
| Controller Kubernetes Bilbao | `172.16.0.11/24` |
| Worker 1 Kubernetes Bilbao | `172.16.0.13/24` |
| Worker 2 Kubernetes Bilbao | `172.16.0.14/24` |
| Edge Bilbao, red PoP | `172.16.0.12/24` |
| Edge Bilbao, tránsito | `172.16.1.12/24` |
| Core, tránsito Bilbao | `172.16.1.1/24` |
| Controller Kubernetes Donosti | `172.16.0.21/24` |
| Worker 1 Kubernetes Donosti | `172.16.0.23/24` |
| Worker 2 Kubernetes Donosti | `172.16.0.24/24` |
| Edge Donosti, red PoP | `172.16.0.22/24` |
| Edge Donosti, tránsito | `172.16.2.22/24` |
| Core, tránsito Donosti | `172.16.2.1/24` |

Las direcciones de los workers `.13`, `.14`, `.23` y `.24` son propuestas de planificación, no asignaciones ya confirmadas por MAAS. Reservarlas en MAAS o sustituirlas por las direcciones que se decidan para el despliegue. La dirección del controller debe quedar reservada porque también será el endpoint underlay del peer WireGuard del Edge.

Las dos LAN de PoP pueden conservar el mismo prefijo en ubicaciones físicamente separadas. No deben interconectarse ni anunciarse entre sí.

### 2.3. CIDR de Kubernetes

Se conservan como referencia los CIDR diferenciados de la maqueta:

-   Bilbao: `192.168.0.0/16`.
-   Donosti: `192.169.0.0/16`.

La configuración del CNI y del Pod CIDR debe hacerse mediante las
opciones soportadas por la revisión de Canonical Kubernetes desplegada.
No se debe instalar Calico encima del CNI que gestiona el charm ni
asumir que el CNI de GNS3 se traslada a MAAS.

### 2.4: WireGuard y BGP

Se establece **un único túnel WireGuard por PoP**, entre el controller Kubernetes de ese PoP y su Edge local. El controller actúa como gateway del túnel. Los dos workers no tienen interfaz WireGuard ni peers WireGuard propios.

| PoP | Extremo Kubernetes | Extremo Edge | Red WG |
|---|---|---|---|
| Bilbao | Controller `10.200.0.1/30` | Edge `10.200.0.2/30` | `10.200.0.0/30` |
| Donosti | Controller `10.201.0.1/30` | Edge `10.201.0.2/30` | `10.201.0.0/30` |

WireGuard cifra el transporte entre controller y Edge. No ejecuta BGP. La sesión BGP de MetalLB con el Edge debe utilizar las direcciones WireGuard indicadas, siempre que la configuración soportada por la versión desplegada permita fijar el speaker/BGP peer en el controller y seleccionar esas direcciones.

**Condición necesaria:** el speaker de MetalLB que establece la sesión BGP con el Edge debe ejecutarse en el controller, o la solución gestionada por el charm debe proporcionar un mecanismo equivalente para que el vecino BGP tenga como origen la dirección WireGuard del controller. No se debe asumir que MetalLB, por defecto, ejecutará el speaker únicamente en el controller. Hay que verificar la capacidad de fijar la selección de nodos del speaker mediante la interfaz soportada por el charm `k8`.

El Edge anuncia/aprende la VIP a través de esa sesión BGP. El tráfico dirigido a la VIP llega por WireGuard al controller y el dataplane de Kubernetes/Cilium debe entregarlo al backend del Service, que puede estar en cualquiera de los tres nodos. Por ello, Cilium y el encaminamiento entre nodos deben estar operativos. No basta con que el túnel esté levantado.

No se crea un túnel directo Bilbao–Donosti. Tampoco se crean peers WireGuard para los workers.

### 2.5. VIP Anycast

La VIP común del servicio es:

``` text
198.51.100.3/32
```

El mismo prefijo se asigna a un Service `LoadBalancer` en cada clúster.
MetalLB anuncia el prefijo al Edge local y cada Edge lo propaga al Core
por eBGP.

``` text
                         Core AS111
                         /        \
                        /          \
              Edge Bilbao        Edge Donosti
                 AS222               AS333
                   |                   |
               WireGuard           WireGuard
                   |                   |
            MetalLB Bilbao      MetalLB Donosti
                AS64512             AS64513
                   |                   |
             Kubernetes           Kubernetes
               Bilbao               Donosti

                 VIP común: 198.51.100.3/32
```

La política inicial de Core conserva Bilbao como preferido con Local
Preference 200 y Donosti como respaldo con Local Preference 100. Esta
política ya fue validada en la maqueta y no se modifica durante la
migración salvo que sea imprescindible.

## 3. Diferencias entre kubeadm y Juju

En GNS3 se utilizó kubeadm, Calico y una instalación manual de MetalLB.
En MAAS se utilizará Canonical Kubernetes gestionado por Juju.

Por tanto:

-   No ejecutar `kubeadm init`, `kubeadm join` ni `kubeadm reset` en las
    máquinas gestionadas por Juju.
-   No instalar manualmente otro CNI sobre el CNI que gestiona el charm.
-   No instalar MetalLB por Helm ni aplicar manifiestos upstream de
    MetalLB por defecto.
-   No modificar Cilium fuera de las opciones, relaciones o acciones
    soportadas por la versión del charm `k8`.
-   La configuración de MetalLB debe realizarse mediante el mecanismo
    soportado por el charm instalado.
-   WireGuard en los nodos Kubernetes es un componente del sistema
    operativo y debe instalarse y mantenerse mediante un mecanismo
    persistente compatible con la gestión de las máquinas.
-   WireGuard y FRR de los routers no se migran ni se reconstruyen.

La configuración concreta de MetalLB, sus peers, pools y anuncios debe
obtenerse de la documentación y metadatos de la revisión del charm
desplegada. No inventar nombres de opciones de Juju.

## 4. Prerrequisitos y comprobaciones

Antes de desplegar:

1.  MAAS tiene registradas y disponibles las máquinas destinadas a ambos
    PoPs.
2.  Las máquinas están conectadas a las VLAN y subredes correctas.
3.  Los modelos `pop-bilbo` y `pop-donosti` existen en el controlador
    Juju previsto.
4.  Se han inventariado las aplicaciones y unidades existentes,
    constraints y relaciones.
5.  Los routers conservan las direcciones, ASN, vecinos y políticas FRR
    de la maqueta.
6.  Las ACL/firewall permiten el tráfico necesario entre cada nodo y su
    Edge y entre Edge y Core.
7.  No existe conectividad IP no deseada entre los dos clústeres.
8.  Se dispone de acceso de administración independiente de las
    interfaces de servicio.
9.  Se conoce la dirección underlay definitiva de cada nuevo nodo
    Kubernetes.
10. Se ha definido cómo se instalará y persistirá WireGuard en las
    máquinas MAAS.

Comandos iniciales desde el equipo administrador:

``` bash
juju controllers
juju clouds
juju models
juju switch
```

Seleccionar y revisar Bilbao:

``` bash
juju switch <controlador>:pop-bilbo
juju status --relations
juju show-model
```

Seleccionar y revisar Donosti:

``` bash
juju switch <controlador>:pop-donosti
juju status --relations
juju show-model
```

Guardar las salidas de `juju status --relations`, `juju show-model` y la
configuración actual antes de realizar cambios.

## 5. Inventario del charm y del despliegue Juju

Antes de desplegar o modificar Canonical Kubernetes, identificar la
versión exacta del charm y las opciones soportadas:

``` bash
juju status
juju config k8
juju show-charm k8
juju actions k8
```

Si `juju show-charm` no está disponible en la versión instalada,
consultar los metadatos mediante el método soportado por esa versión de
Juju.

Revisar específicamente:

-   Versión y revisión del charm `k8`.
-   Configuración de red y CNI.
-   Selección de interfaz y dirección de nodo.
-   CIDR de Pods.
-   Gestión de LoadBalancer/MetalLB.
-   Opciones para ASN local, peers, direcciones de peer y anuncios.
-   Relaciones entre `k8` y `k8-worker`.
-   Acciones disponibles para configurar o reconciliar componentes de
    red.

No aplicar aún configuración de MetalLB. Primero confirmar qué interfaz
expone la revisión desplegada y si se gestiona por opciones, relaciones,
integraciones o acciones.

## 6. Despliegue de los clústeres mediante Juju

La estructura objetivo es:

-   Modelo `pop-bilbo`, con `k8` y `k8-worker`.
-   Modelo `pop-donosti`, con `k8` y `k8-worker`.

Si los modelos ya contienen aplicaciones funcionales, no volver a
desplegarlas sin revisar el estado. No ejecutar comandos destructivos
sobre un modelo en producción.

### 6.1. Bilbao

``` bash
juju switch <controlador>:pop-bilbo
juju status --relations
```

Comprobar que `k8` y las unidades `k8-worker` están desplegadas y en
estado esperado.

Si es un despliegue nuevo, utilizar el procedimiento correspondiente a
la versión exacta del charm y a la configuración MAAS. No utilizar una
línea `juju deploy` genérica sin verificar canal, revisión, constraints,
número de unidades y opciones.

Obtener el kubeconfig mediante el método soportado por el charm y
guardarlo en:

``` text
~/.kube/config
```

Verificar:

``` bash
kubectl config current-context
kubectl cluster-info
kubectl get nodes -o wide
```

Comprobar el endpoint de API y los nodos; no confiar únicamente en el
nombre del contexto.

### 6.2. Donosti

``` bash
juju switch <controlador>:pop-donosti
juju status --relations
```

Obtener el kubeconfig de Donosti y guardarlo en:

``` text
~/.kube/donosti-config
```

Verificar:

``` bash
kubectl --kubeconfig ~/.kube/donosti-config cluster-info
kubectl --kubeconfig ~/.kube/donosti-config get nodes -o wide
```

Los dos clústeres deben permanecer independientes. No unir nodos de un
PoP al otro clúster ni crear una relación de red entre ellos que no
forme parte del diseño.

## 7. Red de los nodos Kubernetes

Cada PoP tendrá tres nodos en la LAN correspondiente:

- Bilbao: controller `172.16.0.11`, workers `172.16.0.13` y `172.16.0.14`.
- Donosti: controller `172.16.0.21`, workers `172.16.0.23` y `172.16.0.24`.

Los workers utilizan la red física del PoP y la red de nodos de Kubernetes. No tienen WireGuard. El controller tiene, además de su interfaz underlay, la interfaz `wg0`.

En cada una de las seis máquinas, comprobar:

```bash
ip -br address
ip route
ip link
```

Desde cada clúster:

```bash
kubectl get nodes -o wide
kubectl get pods -A -o wide
```

Verificar que Kubernetes utiliza la NIC y la dirección de nodo correctas. No asumir que el nombre de interfaz será `enp0s8`; los nombres definitivos deben obtenerse de MAAS y del sistema operativo.

## 8: WireGuard en los controllers MAAS

### 8.1. Diseño y alcance

WireGuard se instala exclusivamente en el controller de cada clúster:

- Controller Bilbao: `wg0`, `10.200.0.1/30`.
- Edge Bilbao: `wg0`, `10.200.0.2/30`.
- Controller Donosti: `wg0`, `10.201.0.1/30`.
- Edge Donosti: `wg0`, `10.201.0.2/30`.

Los workers no instalan WireGuard, no generan claves WireGuard y no se añaden como peers en los Edge.

Se genera una clave privada nueva e independiente para cada controller MAAS. Las claves de los Edge pueden conservarse si las máquinas Edge no cambian. Las claves privadas que se expusieron durante las pruebas de laboratorio deben considerarse comprometidas y no reutilizarse.

### 8.2. Instalar WireGuard y generar claves en cada controller

En el controller de cada PoP:

```bash
sudo apt update
sudo apt install -y wireguard
sudo install -d -m 700 /etc/wireguard

sudo sh -c 'umask 077; wg genkey > /etc/wireguard/privatekey'
sudo sh -c 'wg pubkey < /etc/wireguard/privatekey > /etc/wireguard/publickey'

sudo cat /etc/wireguard/publickey
```

Registrar la clave pública en el Edge correspondiente. No copiar ni publicar la clave privada. No utilizar una misma clave en ambos controllers.

### 8.3. Controller Bilbao

Archivo `/etc/wireguard/wg0.conf` en el controller Bilbao:

```ini
[Interface]
Address = 10.200.0.1/30
ListenPort = 51820
PrivateKey = <PRIVATE_KEY_CONTROLLER_BILBAO>

[Peer]
PublicKey = <PUBLIC_KEY_EDGE_BILBAO>
Endpoint = 172.16.0.12:51820
AllowedIPs = 10.200.0.2/32,172.16.1.1/32
PersistentKeepalive = 25
```

`172.16.0.12` es el endpoint underlay del Edge Bilbao; `10.200.0.2` es su dirección WireGuard. La inclusión de `172.16.1.1/32` debe conservarse solo si se necesita alcanzar Core a través del túnel en el diseño final. No introducir prefijos adicionales en `AllowedIPs` sin definir qué tráfico debe circular por WireGuard.

### 8.4. Peer en Edge Bilbao

Actualizar únicamente el peer del antiguo nodo Kubernetes en Edge Bilbao:

```ini
[Peer]
PublicKey = <PUBLIC_KEY_CONTROLLER_BILBAO>
Endpoint = 172.16.0.11:51820
AllowedIPs = 10.200.0.1/32
PersistentKeepalive = 25
```

La ruta `198.51.100.3/32` no debe añadirse automáticamente a `AllowedIPs` del peer Edge si el diseño BGP y la tabla de routing ya determinan el next-hop y la interfaz de salida. En WireGuard, `AllowedIPs` también selecciona el peer de salida; debe reflejar las direcciones de destino que realmente se encaminan a ese peer, no sustituir la política BGP.

### 8.5. Controller Donosti

Archivo `/etc/wireguard/wg0.conf` en el controller Donosti:

```ini
[Interface]
Address = 10.201.0.1/30
ListenPort = 51820
PrivateKey = <PRIVATE_KEY_CONTROLLER_DONOSTI>

[Peer]
PublicKey = <PUBLIC_KEY_EDGE_DONOSTI>
Endpoint = 172.16.0.22:51820
AllowedIPs = 10.201.0.2/32,172.16.2.1/32
PersistentKeepalive = 25
```

La inclusión de `172.16.2.1/32` debe justificarse por las rutas requeridas en el diseño final, igual que en Bilbao.

### 8.6. Peer en Edge Donosti

Actualizar únicamente el peer del antiguo nodo Kubernetes en Edge Donosti:

```ini
[Peer]
PublicKey = <PUBLIC_KEY_CONTROLLER_DONOSTI>
Endpoint = 172.16.0.21:51820
AllowedIPs = 10.201.0.1/32
PersistentKeepalive = 25
```

No reemplazar el resto de la configuración `wg0.conf` de los Edge.

### 8.7. Forwarding y encaminamiento

El objetivo es que el tráfico que llega desde el Edge por el túnel al controller pueda alcanzar la VIP del Service y que Kubernetes/Cilium lo entregue al backend, incluso si el Pod está en un worker.

Antes de habilitar forwarding o añadir rutas, determinar exactamente el camino de datos:

1. La sesión BGP MetalLB–Edge debe establecerse usando el controller y su dirección `wg0`.
2. El Edge debe tener como next-hop para la VIP la dirección WireGuard del controller.
3. El controller debe recibir los paquetes destinados a la VIP y el dataplane del Service de Kubernetes/Cilium debe procesarlos.
4. Si el backend está en un worker, Cilium debe proporcionar la conectividad inter-nodo y el camino de retorno.
5. No se deben anunciar los Pod CIDR por WireGuard salvo que el diseño de routing lo requiera expresamente.
6. No se debe añadir NAT para resolver problemas de reachability.

En el controller, comprobar:

```bash
sysctl net.ipv4.ip_forward
ip route
ip rule
ip route get 198.51.100.3
```

En el Edge, comprobar:

```bash
sysctl net.ipv4.ip_forward
ip route
ip route get 198.51.100.3
```

El forwarding IPv4 debe habilitarse donde el diseño de encaminamiento realmente requiera que la máquina reenvíe paquetes entre interfaces. No activar forwarding indiscriminadamente en todos los nodos.

**Importante:** no copiar las rutas manuales de GNS3 (`192.168.1.0/24`, `enp0s8`, etc.) sin verificar las redes e interfaces reales de MAAS. La red de gestión del laboratorio no tiene por qué existir en el despliegue final. Tampoco se deben añadir rutas hacia el otro PoP.

### 8.8. Activación y comprobación

En cada controller:

```bash
sudo chmod 600 /etc/wireguard/wg0.conf
sudo systemctl enable --now wg-quick@wg0
sudo systemctl status wg-quick@wg0 --no-pager
sudo wg show
ip -br address show wg0
ip route
```

Pruebas:

```bash
# Controller Bilbao
ping -c 3 10.200.0.2

# Controller Donosti
ping -c 3 10.201.0.2
```

En cada Edge:

```bash
sudo wg show
```

Criterios: handshake reciente, contadores de transferencia que aumentan, conectividad bidireccional y endpoint underlay correcto.

### 8.9. Persistencia con MAAS/Juju

WireGuard es configuración del sistema operativo de la máquina controller, no una segunda instalación de CNI ni un componente que deba desplegarse como Pod.

Gestionar la instalación y configuración mediante cloud-init/provisioning de MAAS o Ansible, con claves generadas individualmente en cada máquina. No asumir que una edición manual dentro de una unidad Juju es persistente. Verificar reinicios y operaciones normales de Juju.

No introducir la clave privada en user-data compartido entre máquinas. Restringir permisos de `/etc/wireguard` y de `wg0.conf`.

### 8.10. Consideración de disponibilidad

Con este diseño, el controller es un punto único de fallo para el túnel WireGuard del PoP. Si falla el controller, el túnel de ese PoP cae aunque los workers sigan ejecutando Pods. La redundancia de gateway queda expresamente fuera de esta fase y podrá añadirse posteriormente.

## 9: MetalLB gestionado por el charm `k8`

Añadir a la sección 9.1 esta comprobación obligatoria:

> Como solo el controller tiene WireGuard, hay que confirmar cómo puede el charm fijar el speaker BGP de MetalLB al controller o configurar una selección equivalente de nodos. No asumir que MetalLB establecerá automáticamente la sesión desde `10.200.0.1` o `10.201.0.1`. Si el speaker anuncia desde un worker sin WireGuard, la sesión BGP no podrá utilizar el túnel descrito. La solución debe estar soportada por la revisión exacta del charm y verificarse antes de dar por válida la arquitectura.

En la tabla de parámetros lógicos de la sección 9.2, las direcciones quedan así:

| Parámetro | Bilbao | Donosti |
|---|---|---|
| ASN MetalLB | 64512 | 64513 |
| Peer BGP (Edge) | `10.200.0.2` | `10.201.0.2` |
| ASN peer | 222 | 333 |
| Dirección local BGP prevista | `10.200.0.1` | `10.201.0.1` |
| Nodo previsto para speaker BGP | Controller | Controller |
| Pool VIP | `198.51.100.3/32` | `198.51.100.3/32` |
| Anuncio | BGP | BGP |

La dirección local BGP y la selección del controller son objetivos de diseño pendientes de validar con el charm. No aplicar CRD ni parches manuales sin confirmar la interfaz soportada.

## 10. FRR en los routers existentes

Los routers conservan sus ASNs y enlaces de tránsito:

-   Core: AS111.
-   Edge Bilbao: AS222.
-   Edge Donosti: AS333.

Las sesiones eBGP Edge--Core se mantienen:

  Sesión                  ASN local   ASN remoto
  --------------------- ----------- ------------
  Edge Bilbao → Core            222          111
  Edge Donosti → Core           333          111
  Core → Edge Bilbao            111          222
  Core → Edge Donosti           111          333

En cada Edge también se mantiene la sesión eBGP con MetalLB a través de
WireGuard:

  Sesión                             ASN local   ASN remoto
  -------------------------------- ----------- ------------
  Edge Bilbao ↔ MetalLB Bilbao             222        64512
  Edge Donosti ↔ MetalLB Donosti           333        64513

Los routers no se migran. Su configuración FRR validada se conserva.
Solo se actualizan los peers WireGuard de los nuevos nodos Kubernetes y,
si cambia la dirección underlay del nodo, sus endpoints.

Comprobar en cada router:

``` bash
sudo vtysh -c "show bgp summary"
sudo vtysh -c "show bgp ipv4 unicast"
sudo vtysh -c "show ip route"
```

En Core:

``` bash
sudo vtysh -c "show bgp ipv4 unicast 198.51.100.3/32"
sudo vtysh -c "show ip route 198.51.100.3/32"
```

No cambiar las políticas Local Preference hasta confirmar que Core
recibe ambos caminos.

## 11. Desplegar la aplicación de prueba

La aplicación Flask Bench se despliega en ambos clústeres. La imagen
debe estar disponible en un registro accesible por todos los nodos. No
depender de una imagen local importada en containerd durante la maqueta
GNS3.

Crear en cada clúster:

-   Namespace `flask-bench`.
-   Secret `flask-bench-secret`, si la aplicación lo necesita.
-   Deployment `flask-bench`.
-   Service `LoadBalancer` con VIP `198.51.100.3`.
-   HPA con los parámetros definidos.

Los manifiestos de aplicación sí se pueden aplicar con `kubectl`. Esto
no equivale a instalar o administrar manualmente Cilium o MetalLB.

### 11.1. Namespace

Archivo `namespace.yaml`:

``` yaml
apiVersion: v1
kind: Namespace
metadata:
  name: flask-bench
```

### 11.2. Deployment

Archivo `deployment.yaml`:

``` yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: flask-bench
  namespace: flask-bench
spec:
  replicas: 2
  selector:
    matchLabels:
      app: flask-bench
  template:
    metadata:
      labels:
        app: flask-bench
    spec:
      containers:
        - name: flask-bench
          image: <REGISTRY>/flask-bench:1.0
          imagePullPolicy: IfNotPresent
          ports:
            - name: http
              containerPort: 80
              protocol: TCP
          envFrom:
            - secretRef:
                name: flask-bench-secret
          resources:
            requests:
              cpu: 100m
              memory: 128Mi
            limits:
              cpu: "1"
              memory: 512Mi
```

Sustituir `<REGISTRY>` por el registro real. Si la aplicación no
necesita secretos, retirar `envFrom.secretRef`.

### 11.3. Service Bilbao

Archivo `service-bilbao.yaml`:

``` yaml
apiVersion: v1
kind: Service
metadata:
  name: flask-bench
  namespace: flask-bench
spec:
  type: LoadBalancer
  loadBalancerIP: 198.51.100.3
  selector:
    app: flask-bench
  ports:
    - name: http
      protocol: TCP
      port: 80
      targetPort: http
```

### 11.4. Service Donosti

Archivo `service-donosti.yaml`:

``` yaml
apiVersion: v1
kind: Service
metadata:
  name: flask-bench
  namespace: flask-bench
spec:
  type: LoadBalancer
  loadBalancerIP: 198.51.100.3
  selector:
    app: flask-bench
  ports:
    - name: http
      protocol: TCP
      port: 80
      targetPort: http
```

Ambos Services solicitan intencionadamente la misma VIP. La asociación
de cada Service a su pool local debe configurarse mediante el mecanismo
de MetalLB soportado por el charm. No añadir anotaciones de pool hasta
confirmar el nombre y mecanismo reales.

### 11.5. HPA

Archivo `hpa.yaml`:

``` yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: flask-bench
  namespace: flask-bench
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: flask-bench
  minReplicas: 2
  maxReplicas: 6
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 70
```

La disponibilidad de métricas debe comprobarse mediante el mecanismo
compatible con Canonical Kubernetes. No instalar automáticamente el
Metrics Server de la maqueta kubeadm.

### 11.6. Crear el Secret

No incluir valores reales del Secret en el repositorio ni en esta guía.
Crear el Secret después del namespace, por separado en cada clúster:

``` bash
kubectl --kubeconfig ~/.kube/config -n flask-bench create secret generic flask-bench-secret \
  --from-literal=<CLAVE_1>='<VALOR_1>' \
  --from-literal=<CLAVE_2>='<VALOR_2>'
```

``` bash
kubectl --kubeconfig ~/.kube/donosti-config -n flask-bench create secret generic flask-bench-secret \
  --from-literal=<CLAVE_1>='<VALOR_1>' \
  --from-literal=<CLAVE_2>='<VALOR_2>'
```

Los marcadores deben sustituirse por las variables que realmente consuma
la aplicación. Si no necesita secretos, omitir la creación y retirar
`envFrom.secretRef`.

### 11.7. Aplicar los manifiestos

Desde el equipo administrador:

``` bash
mkdir -p ~/maas-juju-lab/manifests
cd ~/maas-juju-lab
```

Guardar los YAML anteriores en `manifests/`.

Bilbao:

``` bash
kubectl --kubeconfig ~/.kube/config apply -f manifests/namespace.yaml
# Crear el Secret si procede.
kubectl --kubeconfig ~/.kube/config apply -f manifests/deployment.yaml
kubectl --kubeconfig ~/.kube/config apply -f manifests/service-bilbao.yaml
kubectl --kubeconfig ~/.kube/config apply -f manifests/hpa.yaml
```

Donosti:

``` bash
kubectl --kubeconfig ~/.kube/donosti-config apply -f manifests/namespace.yaml
# Crear el Secret si procede.
kubectl --kubeconfig ~/.kube/donosti-config apply -f manifests/deployment.yaml
kubectl --kubeconfig ~/.kube/donosti-config apply -f manifests/service-donosti.yaml
kubectl --kubeconfig ~/.kube/donosti-config apply -f manifests/hpa.yaml
```

Comprobar en ambos:

``` bash
kubectl --kubeconfig ~/.kube/config -n flask-bench get deploy,pods,svc,hpa -o wide
kubectl --kubeconfig ~/.kube/donosti-config -n flask-bench get deploy,pods,svc,hpa -o wide
```

## 12: Validación por etapas

En la Etapa A, comprobar tres nodos por clúster:

```bash
kubectl get nodes -o wide
```

Criterio: un controller y dos workers `Ready` en cada PoP.

En la Etapa C, ejecutar `wg show` únicamente en los controllers y Edge. No esperar interfaces `wg0` en los workers.

Añadir una validación de dataplane después de la Etapa D:

1. Confirmar que el speaker BGP está en el controller.
2. Confirmar que la sesión BGP se establece desde la dirección WireGuard del controller.
3. Confirmar que Core aprende la VIP a través del Edge correspondiente.
4. Colocar una réplica de `flask-bench` en un worker y probar el acceso a la VIP desde Core.
5. Repetir la prueba con las réplicas distribuidas entre los workers.
6. Confirmar que el retorno funciona y que no se ha introducido NAT.

No considerar suficiente una prueba de ping entre las dos IP WireGuard: también hay que probar el tráfico real hacia el Service LoadBalancer y hacia Pods alojados en workers.

## 13. Política de preferencia BGP

La política inicial validada en Core es:

  PoP         Local Preference
  --------- ------------------
  Bilbao                   200
  Donosti                  100

La Local Preference se aplica inbound en Core a las rutas recibidas de
los Edge. Es un atributo interno del AS y no se propaga por eBGP a los
Edge.

Antes de modificarla:

1.  Guardar la configuración FRR actual.
2.  Confirmar que ambos caminos están presentes.
3.  Aplicar o conservar las route-maps que permiten el prefijo y asignan
    la preferencia.
4.  Realizar soft reset inbound si procede.
5.  Verificar best path y ruta instalada.
6.  Probar conectividad y retorno.

La configuración exacta debe integrarse con las route-maps existentes.
No sustituir una política `LAB-PERMIT` por una route-map que no permita
explícitamente las rutas esperadas.

No se modifica la preferencia durante la migración salvo que sea
necesario para restaurar el estado validado.

## 14. Persistencia, operación y seguridad

-   Las claves privadas WireGuard se generan en cada nodo y se almacenan
    con permisos restrictivos.
-   Las claves privadas no se incluyen en repositorios, manifiestos ni
    documentación.
-   Las configuraciones FRR de los routers se respaldan antes de
    cualquier cambio.
-   Los cambios de red de las máquinas MAAS se realizan mediante el
    mecanismo de gestión previsto.
-   WireGuard debe sobrevivir a reinicios y a operaciones normales de
    mantenimiento.
-   No utilizar NAT para resolver problemas de reachability.
-   Mantener separados los CIDR de Pods, servicios, gestión, underlay,
    tránsito y WireGuard.
-   No solapar los CIDR de Pods entre clústeres si se requiere
    intercambiar rutas entre ellos en fases posteriores.
-   Restringir BGP TCP/179 a los vecinos previstos.
-   Restringir WireGuard UDP/51820 a los endpoints previstos.
-   Permitir únicamente el tráfico de aplicación y control requerido.
-   Documentar cada cambio de Juju, FRR, WireGuard y firewall.
-   No asumir que una modificación manual dentro de una unidad Juju es
    persistente.

## 15. Plan de reversión

Antes de intervenir:

-   Respaldar la configuración FRR de Core y Edge.
-   Respaldar la configuración WireGuard sin exponer claves privadas.
-   Guardar `juju status --relations`, configuración de charms y
    asignaciones MAAS.
-   Registrar manifiestos y parámetros de la aplicación.
-   Registrar estado BGP y rutas activas.
-   Mantener disponible el PoP que todavía no se haya migrado.

Si un PoP no supera las validaciones:

1.  No retirar la ruta funcional del otro PoP.
2.  Retirar o desactivar el anuncio del PoP que falla mediante el
    mecanismo soportado por el charm/MetalLB.
3.  Verificar que Core conserva el camino del PoP sano.
4.  Restaurar la configuración WireGuard/FRR que se haya modificado.
5.  Corregir el problema antes de volver a anunciar la VIP.

No ejecutar `juju destroy-model`, `kubeadm reset` ni borrar recursos de
red como medida de recuperación rutinaria.

No destruir los antiguos nodos Kubernetes hasta que ambos nuevos
clústeres y el failover hayan superado las pruebas.

## 16. Fase posterior: orquestador Python

La integración del orquestador queda fuera del alcance de esta
migración.

En una fase posterior, el orquestador:

1.  Recogerá estado y métricas de ambos clústeres mediante sus API
    Kubernetes.
2.  Consultará el estado de WireGuard, BGP y routing mediante API REST
    de los routers.
3.  Aplicará umbrales y ventanas de muestras consecutivas.
4.  Decidirá si un PoP es elegible.
5.  En una fase posterior, podrá solicitar un cambio de preferencia a
    una API de control de Core.
6.  La API validará la operación, actualizará la política FRR y
    registrará auditoría.
7.  Se verificará el nuevo best path y el tráfico.

El orquestador no debe ejecutar comandos FRR arbitrarios ni gestionar
directamente las sesiones BGP. La API de control de Core debe exponer
operaciones limitadas, autenticadas y auditadas, con mecanismo de
reversión.

## 17. Criterios de aceptación

-   [ ] Los modelos Juju `pop-bilbo` y `pop-donosti` están operativos e
    independientes.
-   [ ] Los clústeres Canonical Kubernetes están `Ready`.
-   [ ] Solo se han migrado los clústeres Kubernetes.
-   [ ] Core, Edge Bilbao y Edge Donosti permanecen en sus máquinas
    originales.
-   [ ] ASN y redes de tránsito se mantienen.
-   [ ] Los nodos utilizan las interfaces y direcciones correctas de
    MAAS.
-   [ ] WireGuard está activo y persistente entre cada nodo Kubernetes y
    su Edge.
-   [ ] Las claves de los nuevos nodos son nuevas e independientes.
-   [ ] Los Edge reconocen las nuevas claves públicas.
-   [ ] FRR mantiene las sesiones eBGP con Core.
-   [ ] MetalLB, gestionado por el charm `k8`, establece BGP con el Edge
    local.
-   [ ] Ambos clústeres asignan la VIP `198.51.100.3`.
-   [ ] Core aprende dos caminos para `198.51.100.3/32`.
-   [ ] Bilbao es preferido con Local Preference 200.
-   [ ] Donosti funciona como respaldo con Local Preference 100.
-   [ ] El servicio responde desde Core por el camino seleccionado.
-   [ ] Se ha probado el failover al PoP alternativo y la recuperación.
-   [ ] No se ha introducido NAT ni conectividad directa no deseada
    entre clústeres.
-   [ ] Las configuraciones y claves se gestionan de forma persistente y
    segura.
    
Usar estos criterios:

- [ ] Cada PoP tiene un controller y dos workers Kubernetes `Ready`.
- [ ] WireGuard está instalado únicamente en el controller de cada PoP.
- [ ] Existe un único túnel WireGuard por PoP.
- [ ] No existen peers WireGuard para los workers.
- [ ] Las claves privadas de los controllers son nuevas, independientes y persistentes.
- [ ] Los Edge reconocen las nuevas claves públicas de los controllers.
- [ ] El speaker BGP de MetalLB utiliza el controller y la dirección WireGuard local, mediante un mecanismo soportado por el charm.
- [ ] El tráfico que llega por la VIP al controller alcanza correctamente Pods alojados tanto en el controller como en los workers.
- [ ] El camino de retorno funciona sin NAT.
- [ ] Se ha documentado que el controller es un punto único de fallo del túnel en esta fase.




------------------------------------------------------------------------

# Anexo A. Comandos operativos desde Juju y Kubernetes

Este anexo reúne comandos que se ejecutan desde el equipo administrador,
donde están configurados Juju y `kubectl`.

> La configuración de Cilium y MetalLB la gestiona el charm. No instalar
> otra instancia de Cilium/MetalLB ni aplicar directamente CRD de
> MetalLB salvo que la interfaz documentada de la revisión del charm lo
> requiera.

## A.1. Comprobar Juju y los modelos

``` bash
juju version
juju controllers
juju clouds
juju models
```

Bilbao:

``` bash
juju switch pop-bilbo
juju status --relations
juju show-model
juju config k8
juju show-charm k8
juju actions k8
```

Donosti:

``` bash
juju switch pop-donosti
juju status --relations
juju show-model
juju config k8
juju show-charm k8
juju actions k8
```

Guardar las salidas de ambos modelos. No copiar opciones de otra
revisión del charm sin verificarlas.

## A.2. Verificar unidades

En cada modelo:

``` bash
juju status
juju machines
juju show-unit k8/0
```

Si existen workers:

``` bash
juju show-unit k8-worker/0
```

Adaptar los índices a las unidades que muestre `juju status`.

## A.3. Kubeconfig y contextos

Obtener los kubeconfig mediante el método soportado por la revisión del
charm. En el entorno de referencia:

-   Bilbao: `~/.kube/config`.
-   Donosti: `~/.kube/donosti-config`.

Comprobar:

``` bash
kubectl --kubeconfig ~/.kube/config config get-contexts
kubectl --kubeconfig ~/.kube/config cluster-info
kubectl --kubeconfig ~/.kube/config get nodes -o wide

kubectl --kubeconfig ~/.kube/donosti-config config get-contexts
kubectl --kubeconfig ~/.kube/donosti-config cluster-info
kubectl --kubeconfig ~/.kube/donosti-config get nodes -o wide
```

Todos los comandos de administración deben identificar explícitamente el
kubeconfig o contexto para evitar aplicar recursos al clúster
equivocado.

## A.4. Inspección de MetalLB

``` bash
kubectl --kubeconfig ~/.kube/config get pods -A -o wide
kubectl --kubeconfig ~/.kube/config get crd | grep -i metallb
kubectl --kubeconfig ~/.kube/config get ipaddresspools,bgpadvertisements,bgppeers -A

kubectl --kubeconfig ~/.kube/donosti-config get pods -A -o wide
kubectl --kubeconfig ~/.kube/donosti-config get crd | grep -i metallb
kubectl --kubeconfig ~/.kube/donosti-config get ipaddresspools,bgpadvertisements,bgppeers -A
```

Si los tipos de recursos no están instalados, los comandos pueden
devolver un error de tipo desconocido. Esto no autoriza a instalar CRD
manualmente.

## A.5. Secret

Crear el namespace antes del Secret. Sustituir los marcadores por las
variables reales de la aplicación:

``` bash
kubectl --kubeconfig ~/.kube/config -n flask-bench create secret generic flask-bench-secret \
  --from-literal=<CLAVE_1>='<VALOR_1>' \
  --from-literal=<CLAVE_2>='<VALOR_2>'
```

``` bash
kubectl --kubeconfig ~/.kube/donosti-config -n flask-bench create secret generic flask-bench-secret \
  --from-literal=<CLAVE_1>='<VALOR_1>' \
  --from-literal=<CLAVE_2>='<VALOR_2>'
```

No guardar valores reales en el repositorio.

## A.6. Validar Deployment, Service, HPA y métricas

Bilbao:

``` bash
kubectl --kubeconfig ~/.kube/config -n flask-bench get deploy,pods,svc,hpa -o wide
kubectl --kubeconfig ~/.kube/config -n flask-bench describe svc flask-bench
kubectl --kubeconfig ~/.kube/config -n flask-bench describe hpa flask-bench
kubectl --kubeconfig ~/.kube/config top nodes
kubectl --kubeconfig ~/.kube/config top pods -n flask-bench
```

Donosti:

``` bash
kubectl --kubeconfig ~/.kube/donosti-config -n flask-bench get deploy,pods,svc,hpa -o wide
kubectl --kubeconfig ~/.kube/donosti-config -n flask-bench describe svc flask-bench
kubectl --kubeconfig ~/.kube/donosti-config -n flask-bench describe hpa flask-bench
kubectl --kubeconfig ~/.kube/donosti-config top nodes
kubectl --kubeconfig ~/.kube/donosti-config top pods -n flask-bench
```

Si `kubectl top` no funciona o el HPA muestra `unknown`, comprobar la
integración de métricas de Canonical Kubernetes y habilitarla mediante
el mecanismo soportado por el charm. No instalar automáticamente el
manifiesto Metrics Server de kubeadm.

------------------------------------------------------------------------

# Anexo B. Resumen de parámetros que deben trasladarse

| Parámetro | Bilbao | Donosti |
|---|---|---|
| Modelo Juju | `pop-bilbo` | `pop-donosti` |
| Kubeconfig | `~/.kube/config` | `~/.kube/donosti-config` |
| Controller | `172.16.0.11` | `172.16.0.21` |
| Worker 1 (propuesto) | `172.16.0.13` | `172.16.0.23` |
| Worker 2 (propuesto) | `172.16.0.14` | `172.16.0.24` |
| Edge PoP | `172.16.0.12` | `172.16.0.22` |
| Edge tránsito | `172.16.1.12` | `172.16.2.22` |
| Core tránsito | `172.16.1.1` | `172.16.2.1` |
| Pod CIDR de referencia | `192.168.0.0/16` | `192.169.0.0/16` |
| WG controller | `10.200.0.1/30` | `10.201.0.1/30` |
| WG Edge | `10.200.0.2/30` | `10.201.0.2/30` |
| Endpoint WG Edge | `172.16.0.12:51820` | `172.16.0.22:51820` |
| ASN MetalLB | 64512 | 64513 |
| ASN Edge | 222 | 333 |
| VIP | `198.51.100.3/32` | `198.51.100.3/32` |
| Local Preference en Core | 200 | 100 |
| Túneles WireGuard | 1 | 1 |
| Nodo con WireGuard | Controller | Controller |


------------------------------------------------------------------------

# Anexo C. Elementos que requieren confirmación antes de ejecutar

1.  Revisión exacta del charm `k8` y mecanismo soportado para configurar
    MetalLB/BGP.
2.  Dirección underlay definitiva asignada por MAAS a cada nodo.
3.  Interfaz de red que Canonical Kubernetes utilizará como interfaz de
    nodo.
4.  CIDR de Pods admitidos por la configuración del charm.
5.  Método persistente de instalación y configuración de WireGuard en
    las máquinas MAAS.
6.  Rutas de gestión reales y necesidad de rutas `PostUp`/`PostDown`.
7.  Compatibilidad de las ACL/firewall con UDP/51820, TCP/179 y el
    tráfico de servicio.
8.  Método soportado para obtener y renovar los kubeconfig.

9. Confirmar que el charm `k8` permite fijar el speaker BGP de MetalLB al controller o seleccionar explícitamente el nodo que tiene WireGuard.

10. Confirmar que la sesión BGP MetalLB–Edge utiliza como dirección local `10.200.0.1` en Bilbao y `10.201.0.1` en Donosti.

11. Validar el dataplane de Cilium para tráfico recibido por la VIP en el controller y entregado a Pods alojados en cualquiera de los workers.

12. Confirmar las direcciones MAAS definitivas de los dos workers de cada PoP.

13. Aceptar explícitamente que el controller es el punto único de fallo del túnel WireGuard en esta primera fase.

---


**Fin de la guía.** La migración sustituye exclusivamente los clústeres
Kubernetes. Los routers, FRR, ASN, redes de tránsito y arquitectura de
routing se conservan; únicamente se actualizan los peers WireGuard
necesarios para conectar los nuevos nodos MAAS.
