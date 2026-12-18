# anycast-super-guay
# Guía de migración de la maqueta GNS3 a MAAS + Juju

## 1. Objetivo y alcance

Esta guía describe cómo trasladar a la nube MAAS la arquitectura
validada en la maqueta GNS3, sustituyendo los clústeres instalados con
`kubeadm` por clústeres Canonical Kubernetes gestionados mediante Juju.

Se mantienen sin cambios los tres routers FRR de la maqueta:

-   **Core**, AS111.
-   **Edge Bilbao**, AS222.
-   **Edge Donosti**, AS333.

También se mantiene el diseño de red, el direccionamiento de tránsito,
la arquitectura WireGuard y el anuncio Anycast de la VIP común.

La fase de orquestación Python que modificará dinámicamente las
preferencias BGP queda expresamente fuera de esta guía. Se documenta
como una ampliación posterior.

> **Importante:** los comandos y nombres de las aplicaciones Juju se
> deben contrastar con el estado real del controlador y de cada modelo
> antes de ejecutarlos. Esta guía no presupone opciones de configuración
> del charm que no hayan sido verificadas en la versión instalada.

## 2. Arquitectura objetivo

### 2.1. Componentes

Cada PoP tendrá su propio modelo Juju y su propio clúster Kubernetes:

  -----------------------------------------------------------------------
  PoP           Modelo Juju     Aplicación    Aplicación    Edge
                                control plane worker        
  ------------- --------------- ------------- ------------- -------------
  Bilbao        `pop-bilbo`     `k8`          `k8-worker`   Edge Bilbao,
                                                            AS222

  Donosti       `pop-donosti`   `k8`          `k8-worker`   Edge Donosti,
                                                            AS333
  -----------------------------------------------------------------------

El Core permanece fuera de Kubernetes y conserva FRR, AS111.

Los routers de GNS3 se reutilizan tal como están. No se debe reconstruir
ni cambiar su topología para realizar esta migración.

### 2.2. Plano de red

El diseño mantiene tres redes de transporte:

  Red               Uso
  ----------------- --------------------------------------
  `172.16.0.0/24`   Red compartida de acceso de los PoPs
  `172.16.1.0/24`   Tránsito Edge Bilbao--Core
  `172.16.2.0/24`   Tránsito Edge Donosti--Core

Los dos clústeres comparten el medio físico de la red de PoP, pero no
deben obtener conectividad IP directa entre sí. El aislamiento se aplica
mediante filtrado/ACL y la política de túneles. No se debe interpretar
la red compartida de capa 2 como autorización para enrutar tráfico entre
clústeres.

Direcciones de referencia de la maqueta:

  Equipo/interfaz               Dirección
  ----------------------------- ------------------
  Kubernetes Bilbao, red PoP    `172.16.0.11/24`
  Edge Bilbao, red PoP          `172.16.0.12/24`
  Edge Bilbao, tránsito Core    `172.16.1.12/24`
  Core, tránsito Bilbao         `172.16.1.1/24`
  Kubernetes Donosti, red PoP   `172.16.0.21/24`
  Edge Donosti, red PoP         `172.16.0.22/24`
  Edge Donosti, tránsito Core   `172.16.2.22/24`
  Core, tránsito Donosti        `172.16.2.1/24`

Estas direcciones son las de referencia de la maqueta. Antes del
despliegue en MAAS hay que comprobar que las subredes, VLAN, gateways,
reservas y direcciones asignadas por MAAS coinciden con el plan real. No
se deben copiar direcciones a ciegas si la infraestructura MAAS utiliza
otro direccionamiento.

### 2.3. WireGuard y BGP

Se mantiene un túnel independiente entre cada clúster y su Edge:

  Túnel     Nodo Kubernetes   Edge              Red WG
  --------- ----------------- ----------------- -----------------
  Bilbao    `10.200.0.1/30`   `10.200.0.2/30`   `10.200.0.0/30`
  Donosti   `10.201.0.1/30`   `10.201.0.2/30`   `10.201.0.0/30`

WireGuard proporciona conectividad cifrada entre el nodo Kubernetes y su
Edge. **WireGuard no ejecuta BGP**: FRR en el Edge y el speaker BGP de
MetalLB intercambian rutas sobre la interfaz WireGuard.

No se crea un túnel directo Bilbao--Donosti.

ASN previstos:

  Componente            ASN
  ----------------- -------
  Core                  111
  Edge Bilbao           222
  Edge Donosti          333
  MetalLB Bilbao      64512
  MetalLB Donosti     64513

Los ASN de MetalLB son distintos entre PoPs y distintos de los ASN de
sus respectivos Edge, porque las sesiones entre MetalLB y Edge son eBGP.

### 2.4. VIP Anycast

La VIP común del servicio es:

``` text
198.51.100.3/32
```

El mismo prefijo se asigna a un Service `LoadBalancer` en cada clúster.
MetalLB lo anuncia a su Edge local. Cada Edge lo propaga al Core por
eBGP.

El Core aprende dos caminos para el mismo prefijo:

``` text
Core AS111
  ├── Edge Bilbao AS222  ── WireGuard ── MetalLB Bilbao AS64512
  └── Edge Donosti AS333 ── WireGuard ── MetalLB Donosti AS64513

Prefijo común: 198.51.100.3/32
```

La selección del camino se realizará inicialmente con la política BGP ya
validada en Core. La automatización de Local Preference basada en
métricas se abordará en una fase posterior.

## 3. Diferencias importantes entre kubeadm y Juju

La instalación GNS3 utiliza `kubeadm`, Calico y una instalación manual
de MetalLB. En MAAS se utilizará Canonical Kubernetes gestionado por
Juju.

Por tanto:

-   No ejecutar `kubeadm init`, `kubeadm join` ni `kubeadm reset` en las
    máquinas gestionadas por Juju.
-   No instalar manualmente otro CNI sobre el CNI que gestiona el charm.
-   No instalar MetalLB por Helm ni aplicar manualmente sus manifiestos
    upstream en los clústeres gestionados por Juju.
-   No modificar Cilium fuera de las opciones, relaciones o acciones
    soportadas por la versión del charm `k8`.
-   La configuración de MetalLB debe realizarse mediante el mecanismo
    soportado por el charm `k8` instalado.
-   WireGuard en los nodos Kubernetes y la configuración de FRR en los
    routers se mantienen como componentes de red del diseño. Hay que
    asegurar que su instalación y configuración son persistentes y
    compatibles con el ciclo de vida de las máquinas gestionadas por
    MAAS/Juju.

La configuración concreta de MetalLB y sus peers debe obtenerse de la
documentación y de los metadatos de la versión del charm desplegada. No
se deben inventar nombres de opciones de Juju ni asumir que los nombres
de configuración de la versión de la maqueta son idénticos.

## 4. Prerrequisitos y comprobaciones

Antes de desplegar, verificar:

1.  MAAS tiene registradas y disponibles las máquinas destinadas a ambos
    PoPs.
2.  Las máquinas tienen las interfaces conectadas a las VLAN/subredes
    correctas.
3.  Los modelos `pop-bilbo` y `pop-donosti` existen en el controlador
    Juju previsto.
4.  Las aplicaciones y unidades actuales se han inventariado, incluyendo
    sus constraints y relaciones.
5.  Los routers conservan las direcciones, ASN, vecinos y políticas FRR
    de la maqueta.
6.  Las ACL/firewall permiten el tráfico necesario entre cada nodo y su
    Edge, y entre cada Edge y Core.
7.  No existe conectividad IP no deseada entre los dos clústeres.
8.  Se dispone de un procedimiento de acceso de administración
    independiente de las interfaces de servicio.

Comandos iniciales:

``` bash
juju controllers
juju clouds
juju models
juju switch
```

Seleccionar el controlador y el modelo correspondiente antes de
consultar o modificar recursos:

``` bash
juju switch <controlador>:pop-bilbo
juju status --relations
juju show-model
```

Para Donosti:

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

Si el comando `juju show-charm` no está disponible en la versión de Juju
utilizada, consultar los metadatos del charm desde el método soportado
por esa versión.

Revisar específicamente:

-   Versión del charm `k8`.
-   Configuración de red y CNI.
-   Gestión de LoadBalancer/MetalLB.
-   Opciones para ASN local, peers, direcciones de peer y anuncios de
    prefijos.
-   Relaciones entre `k8` y `k8-worker`.
-   Acciones disponibles para configurar o reconciliar los componentes
    de red.

No aplicar aún configuración de MetalLB. Primero hay que confirmar qué
interfaz de configuración expone la versión desplegada del charm y si se
gestiona por opciones, relaciones, integraciones o acciones.

## 6. Despliegue de los clústeres mediante Juju

El despliegue debe reproducir el esquema que ya existe en Juju:

-   Modelo `pop-bilbo`, con `k8` y `k8-worker`.
-   Modelo `pop-donosti`, con `k8` y `k8-worker`.

Si los modelos ya contienen aplicaciones funcionales, no volver a
desplegarlas sin revisar antes el estado. Esta guía contempla tanto una
instalación nueva como la adaptación de modelos existentes, pero no se
deben ejecutar comandos destructivos sobre un modelo en producción.

### 6.1. Bilbao

``` bash
juju switch <controlador>:pop-bilbo
juju status --relations
```

Comprobar que la aplicación control plane `k8` y las unidades
`k8-worker` están desplegadas y que todas las unidades están en estado
esperado.

Si se trata de un despliegue nuevo, utilizar el procedimiento de
despliegue correspondiente a la versión exacta del charm y a la
configuración MAAS disponible. No se incluye aquí una línea
`juju deploy` genérica porque los nombres de canal, revisión,
constraints, número de unidades y opciones deben corresponder al entorno
real.

Comprobar el estado:

``` bash
juju status --relations
```

Obtener el kubeconfig mediante el método soportado por el charm y
guardarlo en el contexto previsto para Bilbao. En el entorno existente
se utiliza:

``` text
~/.kube/config
```

Verificar el contexto y el endpoint:

``` bash
kubectl config current-context
kubectl cluster-info
kubectl get nodes -o wide
```

No confiar únicamente en el nombre del contexto para identificar el
clúster. Comprobar el endpoint de API y los nodos.

### 6.2. Donosti

Repetir el procedimiento en el modelo independiente:

``` bash
juju switch <controlador>:pop-donosti
juju status --relations
```

Obtener y guardar el kubeconfig de Donosti. En el entorno existente se
utiliza:

``` text
~/.kube/donosti-config
```

Verificar el clúster:

``` bash
export KUBECONFIG=~/.kube/donosti-config
kubectl cluster-info
kubectl get nodes -o wide
```

Para volver al kubeconfig por defecto:

``` bash
unset KUBECONFIG
```

Los dos clústeres deben permanecer independientes. No unir los nodos de
un PoP al otro clúster ni crear una relación de red entre ellos que no
forme parte del diseño.

## 7. Red de los nodos Kubernetes

Cada nodo debe utilizar como dirección de nodo la interfaz conectada a
su red de PoP, no la interfaz NAT ni la interfaz de gestión.

Direcciones de referencia:

-   Bilbao: `172.16.0.11`.
-   Donosti: `172.16.0.21`.

En MAAS, verificar que la interfaz y la dirección que utiliza Kubernetes
corresponden a la NIC/VLAN de PoP. La forma de fijar la dirección del
nodo debe ser la soportada por la versión del charm `k8`; no copiar sin
más ajustes de kubelet específicos de la instalación kubeadm.

Comprobaciones desde cada clúster:

``` bash
kubectl get nodes -o wide
kubectl get pods -A -o wide
```

Comprobar también desde el nodo que las rutas y direcciones de red
corresponden al plan de MAAS. No modificar las interfaces de gestión ni
las rutas de administración durante esta fase.

## 8. WireGuard en cada PoP

La topología de túneles no cambia respecto a GNS3.

### 8.1. Bilbao

-   Nodo Kubernetes: `10.200.0.1/30`.
-   Edge Bilbao: `10.200.0.2/30`.
-   Puerto UDP: `51820`.
-   Endpoint del nodo: dirección PoP del Edge Bilbao, puerto `51820`.
-   Endpoint del Edge: dirección PoP del nodo Bilbao, puerto `51820`.

Los `AllowedIPs` deben incluir, además de la IP del peer del túnel, las
direcciones necesarias para el tráfico de control y la VIP Anycast:

-   En el nodo Kubernetes Bilbao: IP del Edge del túnel y dirección de
    tránsito del Core que deba alcanzarse a través del túnel.
-   En Edge Bilbao: IP del nodo del túnel y VIP `198.51.100.3/32`.

### 8.2. Donosti

-   Nodo Kubernetes: `10.201.0.1/30`.
-   Edge Donosti: `10.201.0.2/30`.
-   Puerto UDP: `51820`.
-   Endpoint del nodo: dirección PoP del Edge Donosti, puerto `51820`.
-   Endpoint del Edge: dirección PoP del nodo Donosti, puerto `51820`.

Los `AllowedIPs` deben permitir el tráfico equivalente al de Bilbao,
utilizando las direcciones de Donosti:

-   En el nodo Kubernetes Donosti: IP del Edge del túnel y dirección de
    tránsito del Core que deba alcanzarse a través del túnel.
-   En Edge Donosti: IP del nodo del túnel y VIP `198.51.100.3/32`.

Crear claves independientes para cada extremo y PoP. No reutilizar
claves privadas entre Bilbao y Donosti. Las claves privadas no deben
incluirse en repositorios, manifiestos compartidos ni documentación.

### 8.3. Persistencia y forwarding

La configuración debe sobrevivir a reinicios. Comprobar:

``` bash
sudo systemctl enable --now wg-quick@wg0
sudo wg show
ip address show wg0
ip route
```

En cada Edge debe estar habilitado el forwarding IPv4:

``` bash
sysctl net.ipv4.ip_forward
```

El resultado esperado es `1`. Persistirlo mediante un fichero de
`sysctl` adecuado y comprobarlo tras reiniciar.

No utilizar NAT para este diseño. El encaminamiento se basa en las rutas
BGP y en las rutas de WireGuard.

## 9. MetalLB gestionado por el charm k8

En MAAS no se debe repetir la instalación manual de MetalLB realizada en
GNS3. El charm `k8` es quien gestiona los componentes de red de
Canonical Kubernetes, incluidos los componentes de LoadBalancer según la
versión y configuración del charm.

### 9.1. Confirmar el mecanismo soportado

Antes de configurar:

1.  Consultar `juju config k8`.
2.  Consultar `juju show-charm k8` y las acciones disponibles.
3.  Identificar cómo se configuran los peers BGP de MetalLB.
4.  Identificar cómo se configuran los pools de direcciones y los
    anuncios BGP.
5.  Confirmar cómo se asigna el ASN local por clúster.
6.  Confirmar cómo se garantiza que el speaker anuncia desde el nodo
    correcto.

No aplicar CRDs, manifiestos ni parches manuales a los CRDs de MetalLB
si el charm gestiona esos recursos. En la maqueta GNS3 fue necesario un
ajuste local del esquema de validación ASN de un CRD de MetalLB; ese
parche no debe trasladarse automáticamente a MAAS. Primero hay que
comprobar si la versión gestionada por el charm contiene el mismo
problema y cuál es el procedimiento soportado para resolverlo.

### 9.2. Parámetros lógicos esperados

Aunque la forma de aplicarlos depende del charm, el resultado funcional
debe ser equivalente a esta tabla:

  Parámetro             Bilbao              Donosti
  --------------------- ------------------- -------------------
  ASN MetalLB           64512               64513
  Peer BGP              `10.200.0.2`        `10.201.0.2`
  ASN del peer          222                 333
  Dirección local BGP   `10.200.0.1`        `10.201.0.1`
  Pool VIP              `198.51.100.3/32`   `198.51.100.3/32`
  Anuncio               BGP                 BGP

La dirección local y la dirección del peer son las direcciones del túnel
WireGuard, no las direcciones de tránsito físico.

### 9.3. Evitar anuncios L2 duplicados

En la maqueta GNS3 se utilizó inicialmente un `L2Advertisement` en
Bilbao durante las pruebas. En la arquitectura final ambos PoPs
comparten el medio físico, por lo que no se debe mantener un anuncio L2
simultáneo de la misma VIP desde ambos clústeres.

El objetivo final es que la VIP Anycast se anuncie mediante BGP a través
de cada túnel. No habilitar un anuncio L2 para la VIP en Donosti.
Retirar cualquier anuncio L2 residual de Bilbao únicamente cuando se
haya validado el anuncio BGP y el tráfico de ambos PoPs.

### 9.4. Etiqueta de exclusión del nodo

En GNS3 fue necesario retirar del nodo la etiqueta:

``` text
node.kubernetes.io/exclude-from-external-load-balancers
```

porque impedía que MetalLB anunciase la VIP.

En MAAS/Juju hay que comprobar si el charm o Kubernetes asignan esa
etiqueta y cómo debe gestionarse de forma compatible con Juju. No asumir
que la etiqueta estará presente ni retirarla sin comprobar los logs del
speaker y la política de gestión del charm.

## 10. FRR en los routers

Los routers FRR son los mismos de GNS3 y conservan sus ASNs y enlaces de
tránsito:

-   Core: AS111.
-   Edge Bilbao: AS222.
-   Edge Donosti: AS333.

Las sesiones eBGP Edge--Core se mantienen:

  Vecino                  ASN local   ASN remoto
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

Verificar en cada router:

``` bash
sudo vtysh -c "show ip bgp summary"
sudo vtysh -c "show ip route"
sudo vtysh -c "show ip bgp"
```

En el Core:

``` bash
sudo vtysh -c "show ip bgp summary"
sudo vtysh -c "show ip bgp 198.51.100.3/32"
```

La configuración FRR de la maqueta ya está validada y no forma parte de
la migración de Kubernetes, salvo los ajustes imprescindibles para que
los peers WireGuard y los anuncios de los nuevos clústeres coincidan con
las direcciones reales de MAAS.

No cambiar las políticas de Local Preference hasta haber confirmado que
Core recibe ambos caminos.

## 11. Desplegar la aplicación de prueba

La aplicación Flask Bench se desplegará en ambos clústeres. La imagen
debe estar disponible en el registro accesible por los nodos de cada
clúster. En GNS3 se importó manualmente en containerd; en MAAS se debe
elegir un mecanismo de distribución de imágenes adecuado al entorno
real, evitando depender de una imagen local no presente en todas las
máquinas.

Crear en cada clúster:

-   Namespace `flask-bench`.
-   Secret `flask-bench-secret`.
-   Deployment `flask-bench`.
-   Service `LoadBalancer` con VIP `198.51.100.3`.
-   HPA con los parámetros definidos para la aplicación.

El manifiesto de la aplicación debe ser el mismo en ambos PoPs, salvo
los valores que deban variar por entorno. El Service de cada clúster
debe solicitar la misma VIP Anycast.

Ejemplo de la parte esencial del Service:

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
      targetPort: 80
```

Aplicar y verificar por separado en cada contexto:

``` bash
kubectl get pods -n flask-bench -o wide
kubectl get svc -n flask-bench
kubectl get hpa -n flask-bench
```

La VIP debe aparecer asignada en ambos clústeres. Que ambos Services
muestren la misma VIP es intencionado: es el comportamiento Anycast.

## 12. Validación por etapas

No avanzar a la siguiente etapa hasta que la anterior esté verificada.

### Etapa A: Juju y Kubernetes

En cada modelo:

``` bash
juju status --relations
kubectl get nodes -o wide
kubectl get pods -A
```

Criterios:

-   Aplicaciones Juju en estado esperado.
-   Nodos Kubernetes `Ready`.
-   Pods de sistema funcionando.
-   CNI operativo.
-   No hay errores persistentes de reconciliación.

### Etapa B: WireGuard

En cada nodo Kubernetes y su Edge:

``` bash
sudo wg show
ping -c 3 <IP-WG-del-peer>
```

Criterios:

-   Handshake reciente.
-   Contadores de transferencia aumentan.
-   Conectividad bidireccional por el túnel.
-   Rutas necesarias instaladas.
-   Forwarding IPv4 activo en el Edge.

### Etapa C: MetalLB

En cada clúster:

``` bash
kubectl get svc -n flask-bench
```

Consultar el estado y los logs de MetalLB mediante los recursos y
comandos disponibles en la instalación gestionada por el charm.
Confirmar que el speaker establece la sesión con el Edge local y anuncia
la VIP.

### Etapa D: BGP en los Edge

Edge Bilbao:

``` bash
sudo vtysh -c "show ip bgp summary"
sudo vtysh -c "show ip bgp 198.51.100.3/32"
```

Edge Donosti:

``` bash
sudo vtysh -c "show ip bgp summary"
sudo vtysh -c "show ip bgp 198.51.100.3/32"
```

Criterios:

-   Sesión con MetalLB local establecida.
-   Ruta `198.51.100.3/32` aprendida desde el ASN local de MetalLB.
-   Sesión Edge--Core establecida.

### Etapa E: BGP en Core

En Core:

``` bash
sudo vtysh -c "show ip bgp summary"
sudo vtysh -c "show ip bgp 198.51.100.3/32"
```

Criterio final:

-   Core conoce dos caminos para `198.51.100.3/32`.
-   Un camino procede de Edge Bilbao, AS222.
-   El otro procede de Edge Donosti, AS333.

La tabla BGP puede mostrar un único camino como mejor ruta aunque
existan dos caminos disponibles. Comprobar el número de paths
disponibles y sus next-hops, no limitarse a mirar la ruta instalada en
la tabla de encaminamiento.

### Etapa F: Tráfico

Desde Core, comprobar la ruta seleccionada:

``` bash
ip route get 198.51.100.3
```

Y probar el servicio:

``` bash
curl -v http://198.51.100.3/
```

Comprobar que el tráfico llega al PoP seleccionado y que el retorno
funciona. Para probar el camino alternativo, se puede realizar una
prueba controlada retirando temporalmente el anuncio preferido o
cambiando la política BGP, con una ventana de mantenimiento y un
procedimiento de reversión.

No declarar validado el failover únicamente porque la segunda ruta
aparece en BGP: hay que comprobar también el plano de datos.

## 13. Política de preferencia BGP

Una vez que Core recibe ambos caminos, se puede establecer una
preferencia estática inicial mediante Local Preference en Core.

Política inicial propuesta:

  PoP         Local Preference
  --------- ------------------
  Bilbao                   200
  Donosti                  100

La Local Preference se aplica dentro del AS y se configura inbound en
Core para las rutas recibidas de los Edge. No se propaga por eBGP a los
Edge.

Antes de aplicarla:

1.  Guardar la configuración FRR actual.
2.  Confirmar que ambos caminos están presentes.
3.  Aplicar una route-map que permita el prefijo y asigne la Local
    Preference correspondiente.
4.  Realizar el soft reset inbound de los vecinos si procede.
5.  Verificar el best path y la ruta instalada.
6.  Probar conectividad y retorno.

La configuración exacta debe integrarse con las route-maps existentes.
No sustituir una política `LAB-PERMIT` por una route-map que no permita
explícitamente las rutas esperadas.

## 14. Persistencia, operación y seguridad

-   Las claves privadas WireGuard deben almacenarse con permisos
    restrictivos y fuera del repositorio.
-   Las configuraciones FRR deben guardarse de forma persistente y
    respaldarse antes de cambios.
-   Los cambios de red de las máquinas MAAS deben realizarse mediante el
    mecanismo de gestión previsto, evitando que una modificación manual
    sea sobrescrita por MAAS/Juju.
-   No utilizar NAT para resolver problemas de reachability.
-   Mantener separados los CIDR de Pods, servicios, gestión, underlay,
    tránsito y WireGuard.
-   No solapar los CIDR de Pods entre clústeres si se requiere
    intercambiar rutas entre ellos en fases posteriores. En la maqueta
    se usaron `192.168.0.0/16` para Bilbao y `192.169.0.0/16` para
    Donosti.
-   Restringir BGP TCP/179 a los vecinos previstos.
-   Restringir WireGuard UDP/51820 a los endpoints previstos.
-   Permitir únicamente el tráfico de aplicación y de control requerido.
-   Documentar cada cambio de Juju, FRR, WireGuard y políticas de
    firewall.

## 15. Plan de reversión

La migración debe realizarse por PoP y con una forma de volver al estado
anterior.

Antes de intervenir:

-   Exportar o respaldar la configuración FRR de Core y Edge.
-   Respaldar la configuración WireGuard sin exponer claves privadas.
-   Guardar `juju status --relations`, configuración de charms y
    asignaciones MAAS.
-   Registrar los manifiestos y parámetros de la aplicación.
-   Registrar el estado BGP y las rutas activas.

Si un PoP no supera las validaciones:

1.  No retirar la ruta funcional del otro PoP.
2.  Retirar o desactivar el anuncio del PoP que falla mediante el
    mecanismo soportado por el charm/MetalLB.
3.  Verificar que Core conserva el camino del PoP sano.
4.  Restaurar la configuración previa de FRR/WireGuard si se modificó.
5.  Corregir el problema antes de volver a anunciar la VIP.

No ejecutar `juju destroy-model`, `kubeadm reset` ni borrar recursos de
red como medida de recuperación rutinaria.

## 16. Fase posterior: orquestador Python

La integración del orquestador queda fuera del alcance de esta
migración.

En una fase posterior, el orquestador:

1.  Recogerá métricas de CPU de ambos clústeres.
2.  Aplicará umbrales y ventanas de muestras consecutivas.
3.  Decidirá si conviene cambiar la preferencia de un PoP.
4.  Invocará una API de control de red en Core.
5.  La API validará la operación y actualizará la política FRR de Local
    Preference.
6.  Se verificará el nuevo best path y el tráfico.

El orquestador no debe ejecutar comandos FRR arbitrarios ni gestionar
directamente las sesiones BGP. La API de Core debe exponer operaciones
limitadas y validadas, registrar auditoría y disponer de una opción de
reversión.

## 17. Criterios de aceptación

La migración se considera completada cuando:

-   [ ] Los dos modelos Juju están operativos e independientes.
-   [ ] Los clústeres Canonical Kubernetes están `Ready`.
-   [ ] La red de nodos utiliza las interfaces y direcciones correctas
    de MAAS.
-   [ ] WireGuard está activo y persistente entre cada clúster y su
    Edge.
-   [ ] FRR mantiene las sesiones eBGP con Core.
-   [ ] MetalLB, gestionado por el charm `k8`, establece BGP con el Edge
    local.
-   [ ] Ambos clústeres asignan la VIP `198.51.100.3`.
-   [ ] Core aprende dos caminos para `198.51.100.3/32`.
-   [ ] La política estática de preferencia funciona.
-   [ ] El servicio responde desde Core por el camino seleccionado.
-   [ ] Se ha probado el failover al PoP alternativo.
-   [ ] No se ha introducido NAT ni conectividad directa no deseada
    entre los clústeres.
-   [ ] Las configuraciones y claves se gestionan de forma persistente y
    segura.

------------------------------------------------------------------------

**Fin de la guía.** La parte que requiere confirmación específica antes
de ejecutar es la configuración de MetalLB a través de la versión exacta
del charm `k8` desplegada en Juju. El resto de la arquitectura de
routers, ASN, tránsito, WireGuard y VIP conserva el diseño validado en
GNS3.

## 8.4. Migración de WireGuard desde GNS3 a MAAS/Juju

La arquitectura del túnel se conserva: WireGuard seguirá ejecutándose en
cada nodo Kubernetes y en su Edge correspondiente. No se crea un túnel
entre Bilbao y Donosti.

Al sustituir los nodos kubeadm por máquinas gestionadas por MAAS/Juju,
hay que revisar los parámetros de los peers. Si se conservan las
direcciones underlay y las direcciones de túnel, no es necesario
rediseñar WireGuard.

### Qué se conserva y qué se actualiza

  -----------------------------------------------------------------------
  Elemento                            Acción
  ----------------------------------- -----------------------------------
  Clave privada del nodo Kubernetes   No reutilizar; generar una nueva
  de GNS3                             para el nodo MAAS

  Clave pública del nuevo nodo        Registrar en el peer del Edge
  Kubernetes                          correspondiente

  Claves del Edge                     Se conservan si el Edge no se
                                      sustituye

  Direcciones WG `10.200.0.1/30` y    Se pueden conservar si no hay
  `10.201.0.1/30`                     solapamientos

  Direcciones WG de los Edge `.2`     Se conservan

  Puerto UDP `51820`                  Se conserva si la política de red
                                      lo permite

  Endpoint underlay del nodo          Actualizar si cambia la dirección
                                      IP del nodo MAAS

  `AllowedIPs`                        Revisar y conservar las redes/hosts
                                      necesarios

  Rutas del túnel                     Verificar que se instalan de forma
                                      persistente
  -----------------------------------------------------------------------

Generar una pareja de claves nueva en cada nodo Kubernetes MAAS. No
copiar la clave privada del nodo GNS3 ni reutilizar una misma clave
entre Bilbao y Donosti.

### Ejemplo de configuración para Bilbao

En el nodo Kubernetes de Bilbao, la configuración lógica será:

``` ini
[Interface]
Address = 10.200.0.1/30
ListenPort = 51820
PrivateKey = <NUEVA_CLAVE_PRIVADA_K8S_BILBAO>

[Peer]
PublicKey = <CLAVE_PUBLICA_EDGE_BILBAO>
Endpoint = <IP_UNDERLAY_EDGE_BILBAO>:51820
AllowedIPs = 10.200.0.2/32,172.16.1.1/32
PersistentKeepalive = 25
```

En Edge Bilbao, actualizar el peer del nodo Kubernetes:

``` ini
[Peer]
PublicKey = <NUEVA_CLAVE_PUBLICA_K8S_BILBAO>
Endpoint = <IP_UNDERLAY_K8S_BILBAO>:51820
AllowedIPs = 10.200.0.1/32,198.51.100.3/32
PersistentKeepalive = 25
```

Las direcciones de endpoint deben ser las direcciones underlay reales de
MAAS. No se debe sustituir una dirección de endpoint por una dirección
WireGuard: el endpoint transporta UDP sobre la red underlay.

### Ejemplo de configuración para Donosti

En el nodo Kubernetes de Donosti:

``` ini
[Interface]
Address = 10.201.0.1/30
ListenPort = 51820
PrivateKey = <NUEVA_CLAVE_PRIVADA_K8S_DONOSTI>

[Peer]
PublicKey = <CLAVE_PUBLICA_EDGE_DONOSTI>
Endpoint = <IP_UNDERLAY_EDGE_DONOSTI>:51820
AllowedIPs = 10.201.0.2/32,172.16.2.1/32
PersistentKeepalive = 25
```

En Edge Donosti:

``` ini
[Peer]
PublicKey = <NUEVA_CLAVE_PUBLICA_K8S_DONOSTI>
Endpoint = <IP_UNDERLAY_K8S_DONOSTI>:51820
AllowedIPs = 10.201.0.1/32,198.51.100.3/32
PersistentKeepalive = 25
```

### Orden recomendado de migración

Realizar la migración de un PoP cada vez para mantener el otro como
camino de servicio:

1.  Desplegar y validar el clúster Canonical Kubernetes del PoP en
    MAAS/Juju.
2.  Instalar WireGuard en el nodo Kubernetes mediante un mecanismo
    persistente y compatible con la gestión de la máquina.
3.  Generar una nueva pareja de claves en el nodo MAAS.
4.  Añadir la nueva clave pública al peer correspondiente del Edge.
5.  Actualizar el endpoint del peer del Edge si ha cambiado la IP
    underlay del nodo.
6.  Configurar la interfaz WG del nodo con la dirección de túnel que se
    haya decidido conservar.
7.  Revisar `AllowedIPs`, rutas y forwarding.
8.  Activar el túnel y comprobar handshake y conectividad en ambos
    sentidos.
9.  Comprobar la sesión BGP MetalLB--Edge y el anuncio de la VIP.
10. Solo después de validar el nuevo camino, retirar el peer antiguo de
    GNS3 si ya no se necesita.

### Persistencia y gestión con Juju

La configuración de WireGuard debe sobrevivir a reinicios y a las
operaciones de mantenimiento de las máquinas. Antes de decidir cómo
desplegarlo, comprobar cómo se administran las unidades y el sistema
operativo en la versión concreta del charm `k8`.

No asumir que una modificación manual en el sistema de archivos de una
unidad gestionada por Juju constituye una configuración declarativa
persistente. Elegir un mecanismo soportado para instalar el paquete,
distribuir las claves y mantener `/etc/wireguard/wg0.conf`, por ejemplo
mediante la automatización de configuración de máquinas que se utilice
en el entorno. Proteger las claves privadas con permisos restrictivos y
no almacenarlas en el repositorio de la guía.

Después de configurar cada extremo:

``` bash
sudo systemctl enable --now wg-quick@wg0
sudo wg show
ip address show wg0
ip route
```

Comprobar que el handshake es reciente, que los contadores de
transferencia aumentan y que las rutas hacia el Core y la VIP utilizan
el túnel según el diseño. Si se cambia `AllowedIPs` en caliente con
`wg set`, recordar que ese cambio no actualiza necesariamente las rutas
del sistema ni la configuración persistente; reflejarlo también en
`wg0.conf` y validar el resultado tras reiniciar.

**Conclusión:** si se mantienen los Edge, las direcciones de túnel y el
direccionamiento underlay, la migración no requiere rediseñar WireGuard.
Lo habitual será generar nuevas claves para los nuevos nodos Kubernetes,
registrar sus claves públicas en los Edge y actualizar los endpoints
cuando cambien las IP underlay. Las claves de los Edge y sus direcciones
de túnel pueden permanecer iguales.


---

# Anexo: comandos operativos desde Juju y Kubernetes

Este anexo reúne los comandos que se ejecutan desde el equipo administrador (donde está configurado Juju y `kubectl`) para inspeccionar los modelos, comprobar los clústeres y desplegar la carga `flask-bench`. Los comandos están separados por PoP para evitar aplicar recursos en el contexto equivocado.

> **Importante sobre Canonical Kubernetes (`k8`):** la configuración de Cilium y MetalLB la gestiona el charm. No se deben instalar otra vez MetalLB/Cilium ni aplicar directamente CRD de MetalLB con `kubectl apply`. Primero se inspecciona la versión del charm y sus opciones. Los comandos de descubrimiento de este anexo son seguros; los parámetros concretos de BGP deben configurarse únicamente mediante la interfaz que exponga la versión instalada del charm.

## A. Comprobar Juju y los modelos

Ejecutar desde el equipo administrador:

```bash
juju version
juju controllers
juju clouds
juju models
```

Seleccionar y revisar Bilbao:

```bash
juju switch pop-bilbo
juju status --relations
juju show-model
juju config k8
juju show-charm k8
juju actions k8
```

Revisar Donosti:

```bash
juju switch pop-donosti
juju status --relations
juju show-model
juju config k8
juju show-charm k8
juju actions k8
```

Guardar las salidas de `juju show-charm k8`, `juju config k8` y `juju actions k8` de ambos modelos. Son la referencia para confirmar qué opciones y acciones admite realmente la revisión del charm desplegada. No copiar opciones de otra versión del charm sin verificarlas.

Para volver a un modelo concreto en cualquier momento:

```bash
juju switch pop-bilbo
# o
juju switch pop-donosti
```

## B. Verificar las unidades y obtener acceso a cada Kubernetes

En cada modelo:

```bash
juju status
juju machines
juju show-unit k8/0
```

Comprobar las unidades worker si existen:

```bash
juju show-unit k8-worker/0
```

Los nombres de unidad deben coincidir con los que muestre `juju status`; si hay más de una unidad, adaptar el índice.

Obtener los kubeconfig desde la integración/acción documentada por la versión instalada del charm `k8`. No asumir que una ruta local concreta es universal. Una vez descargados, configurar contextos explícitos. Ejemplo si se guardan en estas rutas:

```bash
export KUBECONFIG="$HOME/.kube/config:$HOME/.kube/donosti-config"
kubectl config get-contexts
kubectl config view --minify
```

Identificar el contexto correcto de cada clúster y asignar alias locales:

```bash
kubectl config get-contexts
kubectl config rename-context <contexto-bilbao> bilbao
kubectl config rename-context <contexto-donosti> donosti
```

Verificar ambos clústeres antes de aplicar nada:

```bash
kubectl --context bilbao get nodes -o wide
kubectl --context donosti get nodes -o wide
kubectl --context bilbao get pods -A
kubectl --context donosti get pods -A
```

En adelante, todos los comandos `kubectl` llevan `--context` explícito.

## C. Inspección de red y servicios del charm

En cada modelo, comprobar primero el estado del charm:

```bash
juju switch pop-bilbo
juju status
juju config k8
juju show-charm k8
```

```bash
juju switch pop-donosti
juju status
juju config k8
juju show-charm k8
```

Desde el equipo administrador, comprobar los recursos Kubernetes que el charm ya haya creado:

```bash
kubectl --context bilbao get pods -A -o wide
kubectl --context bilbao get crd | grep -i metallb
kubectl --context bilbao get ipaddresspools,bgpadvertisements,bgppeers -A
kubectl --context donosti get pods -A -o wide
kubectl --context donosti get crd | grep -i metallb
kubectl --context donosti get ipaddresspools,bgpadvertisements,bgppeers -A
```

Si los tipos de recursos de MetalLB no están instalados, los comandos `get` pueden devolver un error de tipo desconocido; eso no autoriza a instalar CRD manualmente. Consultar la documentación y las opciones de la revisión del charm.

## D. Preparar los manifiestos de la aplicación

Crear un directorio de trabajo:

```bash
mkdir -p ~/maas-juju-lab/manifests
cd ~/maas-juju-lab
```

Crear `manifests/namespace.yaml`:

```yaml
apiVersion: v1
kind: Namespace
metadata:
  name: flask-bench
```

Crear `manifests/deployment.yaml`:

```yaml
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
          image: docker.io/library/flask-bench:1.0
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

Crear `manifests/service.yaml`:

```yaml
apiVersion: v1
kind: Service
metadata:
  name: flask-bench
  namespace: flask-bench
  annotations:
    metallb.io/address-pool: bilbao-pool
spec:
  type: LoadBalancer
  loadBalancerIP: 198.51.100.3
  selector:
    app: flask-bench
  ports:
    - name: http
      port: 80
      targetPort: http
      protocol: TCP
```

Para el manifiesto de Donosti, utilizar el mismo contenido pero cambiar la anotación del pool a `donosti-pool`. La VIP se mantiene intencionadamente igual (`198.51.100.3`) en ambos PoPs porque el diseño es Anycast.

Crear `manifests/hpa.yaml`:

```yaml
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

La imagen debe estar disponible para los nodos Kubernetes de MAAS. Si se usa un registro privado, configurar `imagePullSecrets` y las credenciales correspondientes. `IfNotPresent` no sustituye la publicación de la imagen en un registro accesible.

## E. Crear el Secret sin guardar credenciales en YAML

No incluir valores reales del Secret en el repositorio ni en este documento. Crear el Secret directamente en cada clúster. Sustituir los valores de ejemplo por los nombres de claves y valores que espere la aplicación:

```bash
kubectl --context bilbao -n flask-bench create secret generic flask-bench-secret \
  --from-literal=<CLAVE_1>='<VALOR_1>' \
  --from-literal=<CLAVE_2>='<VALOR_2>'
```

```bash
kubectl --context donosti -n flask-bench create secret generic flask-bench-secret \
  --from-literal=<CLAVE_1>='<VALOR_1>' \
  --from-literal=<CLAVE_2>='<VALOR_2>'
```

Los marcadores `<CLAVE_n>` y `<VALOR_n>` deben reemplazarse por las variables que realmente consuma `flask-bench`; no son valores literales para ejecutar. Si la aplicación no necesita variables secretas, eliminar `envFrom.secretRef` del Deployment y omitir la creación del Secret.

## F. Aplicar los manifiestos en Bilbao y Donosti

Primero crear el namespace en ambos clústeres:

```bash
kubectl --context bilbao apply -f manifests/namespace.yaml
kubectl --context donosti apply -f manifests/namespace.yaml
```

Crear el Secret después del namespace, siguiendo la sección E. Aplicar Deployment, Service y HPA en Bilbao:

```bash
kubectl --context bilbao apply -f manifests/deployment.yaml
kubectl --context bilbao apply -f manifests/service-bilbao.yaml
kubectl --context bilbao apply -f manifests/hpa.yaml
```

Aplicar los recursos equivalentes en Donosti:

```bash
kubectl --context donosti apply -f manifests/deployment.yaml
kubectl --context donosti apply -f manifests/service-donosti.yaml
kubectl --context donosti apply -f manifests/hpa.yaml
```

Para materializar los dos Services separados, guardar dos copias de `service.yaml` como `manifests/service-bilbao.yaml` y `manifests/service-donosti.yaml`, cambiando únicamente el nombre del pool en la anotación. No aplicar el Service genérico además de esas dos copias.

## G. Validar Deployment, Service, HPA y métricas

Bilbao:

```bash
kubectl --context bilbao -n flask-bench get deploy,pods,svc,hpa -o wide
kubectl --context bilbao -n flask-bench describe svc flask-bench
kubectl --context bilbao -n flask-bench describe hpa flask-bench
kubectl --context bilbao top nodes
kubectl --context bilbao top pods -n flask-bench
```

Donosti:

```bash
kubectl --context donosti -n flask-bench get deploy,pods,svc,hpa -o wide
kubectl --context donosti -n flask-bench describe svc flask-bench
kubectl --context donosti -n flask-bench describe hpa flask-bench
kubectl --context donosti top nodes
kubectl --context donosti top pods -n flask-bench
```

Si `kubectl top` no funciona o el HPA muestra `unknown` en las métricas, no dar por validado el escalado. Comprobar la integración de métricas que ofrece la versión desplegada de Canonical Kubernetes y habilitarla mediante el mecanismo soportado por el charm. No instalar automáticamente el manifiesto de Metrics Server utilizado en el laboratorio kubeadm.

## H. WireGuard: comprobaciones desde las máquinas

WireGuard se configura en el nodo Kubernetes y en su Edge correspondiente. La persistencia debe resolverse mediante el mecanismo de configuración de máquinas elegido para MAAS/Juju (por ejemplo, automatización de provisioning/configuración aprobada en el entorno). No considerar una edición manual dentro de una unidad Juju como persistente hasta haber probado que sobrevive a reinicios y reconciliaciones.

En cada extremo, una vez configurado:

```bash
sudo wg show
ip -br address show wg0
ip route
```

Comprobar el handshake y el tráfico hacia el peer del túnel:

```bash
ping -c 3 10.200.0.2   # desde el nodo de Bilbao
ping -c 3 10.201.0.2   # desde el nodo de Donosti
```

Los comandos `ping` deben ejecutarse desde el extremo que corresponda y usando las direcciones del túnel de ese PoP. En Edge, comprobar además el reenvío IPv4:

```bash
sysctl net.ipv4.ip_forward
```

El resultado esperado es `net.ipv4.ip_forward = 1`.

## I. FRR y BGP: comprobaciones en Edge y Core

En cada router FRR:

```bash
sudo vtysh -c 'show ip bgp summary'
sudo vtysh -c 'show ip route'
sudo vtysh -c 'show running-config'
```

En el Core, verificar específicamente que se reciben los dos caminos de la VIP Anycast:

```bash
sudo vtysh -c 'show ip bgp 198.51.100.3/32'
sudo vtysh -c 'show ip bgp summary'
```

El criterio de aceptación es que el Core tenga dos paths para `198.51.100.3/32`, uno aprendido desde Edge Bilbao y otro desde Edge Donosti. La selección de preferencia (Bilbao primario y Donosti respaldo mediante Local Preference) se aplica después de confirmar ambos caminos y siguiendo la política de routing acordada.

## J. MetalLB/BGP: parámetros que deben trasladarse a Juju

Los valores lógicos que deben quedar configurados son:

| Parámetro | Bilbao | Donosti |
|---|---:|---:|
| ASN de MetalLB | 64512 | 64513 |
| ASN del Edge | 222 | 333 |
| Peer WireGuard | 10.200.0.2 | 10.201.0.2 |
| Source WireGuard | 10.200.0.1 | 10.201.0.1 |
| Pool | `bilbao-pool` | `donosti-pool` |
| VIP | 198.51.100.3/32 | 198.51.100.3/32 |

Tras inspeccionar `juju show-charm k8`, `juju config k8` y la documentación de esa revisión, trasladar estos valores a la configuración soportada por el charm. Los nombres de opciones, relaciones y formatos no se fijan aquí porque dependen de la revisión concreta instalada. No ejecutar `kubectl apply` de `IPAddressPool`, `BGPPeer` o `BGPAdvertisement` como alternativa a la interfaz del charm.

Después de configurar BGP mediante Juju, repetir:

```bash
kubectl --context bilbao get pods -A -o wide
kubectl --context donosti get pods -A -o wide
sudo vtysh -c 'show ip bgp summary'
sudo vtysh -c 'show ip bgp 198.51.100.3/32'
```

## K. Checklist final

- [ ] `juju status` muestra las unidades activas en `pop-bilbo` y `pop-donosti`.
- [ ] Los contextos `bilbao` y `donosti` apuntan a clústeres distintos.
- [ ] Los nodos están `Ready`.
- [ ] WireGuard mantiene handshake tras reinicio.
- [ ] FRR mantiene las sesiones BGP tras reinicio.
- [ ] Cada clúster anuncia la VIP `198.51.100.3/32` a su Edge.
- [ ] El Core recibe los dos paths de la VIP.
- [ ] El Service de cada clúster obtiene la VIP esperada.
- [ ] `kubectl top` devuelve métricas y el HPA muestra valores válidos.
- [ ] No se ha instalado una segunda instancia de Cilium o MetalLB.
- [ ] No se ha introducido NAT entre PoPs.
"""

