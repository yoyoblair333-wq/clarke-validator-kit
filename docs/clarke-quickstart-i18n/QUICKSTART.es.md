# Guía rápida del validador de Clarke

Esta guía lleva un servidor Ubuntu recién creado hasta un validador de GenLayer Clarke en marcha. Sigue la guía oficial de instalación de [docs.genlayer.com](https://docs.genlayer.com/validators/setup-guide) y el script de instalación de este kit, [`install.sh`](../../install.sh). Todos los comandos se han verificado con esas fuentes y se copian sin cambios.

Versiones: nodo `v0.6.1`, GenLayer CLI `0.40.1` o posterior, Clarke en la cadena `4221`.

## 1. Antes de empezar

Necesitas un servidor y algunas cosas en tu propio ordenador.

| Recurso | Requisito |
|---|---|
| Memoria | 16 GB de RAM |
| CPU | 8 núcleos, solo AMD64 |
| Disco | 128 GB SSD o NVMe |
| Sistema | Linux de 64 bits (el kit está pensado para Ubuntu 22.04 y 24.04) |
| Software | Docker, Python 3.10 o posterior |

La guía oficial recomienda 128 GB de swap. `install.sh` crea 16 GB; si tu servidor tiene disco de sobra, añade más. Tienes todos los detalles en la página de [requisitos del sistema](https://docs.genlayer.com/validators/system-requirements).

Un validador usa tres direcciones:

| Dirección | Qué es | Dónde vive |
|---|---|---|
| Propietario (owner) | Controla el stake: unirse, depositar, salir, identidad | Tu propio ordenador, nunca el servidor |
| Operador (operator) | Firma las tareas de consenso | El keystore del nodo, en el servidor |
| Cartera del validador (validator wallet) | Un contrato que se crea al unirte; tu identidad on-chain | No tiene clave; la controla el propietario |

Instala la GenLayer CLI en tu ordenador:

```bash
npm install -g genlayer@latest
genlayer --version
```

Las carteras de la CLI no tienen frase semilla. La única forma de recuperarlas es el archivo keystore junto con su contraseña, así que guarda copia de ambos fuera del servidor.

## 2. Registra el validador

En tu ordenador, crea una cuenta de propietario y otra de operador con `genlayer account create`. Después consulta los valores de staking vigentes en Clarke:

```bash
genlayer staking epoch-info --network testnet-clarke
```

Únete con el operador que has creado. Tiene que ser una cuenta de tu CLI local, porque la CLI la usa para firmar una prueba de posesión; con la dirección sola no basta.

```bash
genlayer staking validator-join --amount 50gen --operator <OPERATOR_ADDRESS> \
  --account owner --network testnet-clarke
```

Cambia `50gen` por la cantidad que vayas a depositar. Mientras Clarke esté en la época 0 el mínimo no se aplica, así que se acepta una entrada menor; el validador solo entra en los sorteos cuando su stake propio alcanza el mínimo (42.000 GEN por defecto). Lee [Epoch Zero](https://docs.genlayer.com/validators/epoch-zero) antes de depositar.

Apunta la dirección de la cartera del validador que muestra el comando y compruébala:

```bash
genlayer staking validator-info <VALIDATOR_WALLET> --network testnet-clarke
```

## 3. Consigue tus claves de API

- **Clave RPC de la cadena.** La conexión WebSocket del nodo con la cadena necesita una clave propia. Créala en [app.conduit.xyz/rpc-keys](https://app.conduit.xyz/rpc-keys). Va en el entorno como `GENLAYERNODE_ROLLUP_GENLAYERCHAINRPCKEY`, nunca en las URL ni en `config.yaml`.
- **Clave de LLM.** GenVM necesita al menos un proveedor de LLM. El script auxiliar del kit guarda una clave de OpenRouter como `OPENROUTERKEY`. Para otros proveedores, consulta la [configuración de GenVM](https://docs.genlayer.com/validators/genvm-configuration).

## 4. Instala el nodo

En el servidor, como root:

```bash
git clone https://github.com/yoyoblair333-wq/clarke-validator-kit.git
cd clarke-validator-kit
sudo bash install.sh <VALIDATOR_WALLET_ADDRESS> <OPERATOR_ADDRESS>
```

`install.sh` se encarga de lo siguiente:

- instala Docker, `python3-yaml` y `patchelf`, y añade swap y un cortafuegos que solo deja pasar SSH;
- descarga el nodo `v0.6.1` en `/opt/genlayer/v0.6.1`, comprueba su suma SHA-256 y apunta `/opt/genlayer/current` hacia él;
- ejecuta la configuración de GenVM desde el directorio real de la versión, no desde el enlace `current`;
- escribe `configs/node/config.yaml` con los valores de Clarke y descarga el manifiesto de protocolo de Clarke;
- arranca el contenedor de WebDriver e instala el servicio systemd `genlayer-node`.

El kit comprueba la suma SHA-256, pero no la firma del archivo de sumas. Si quieres comprobar también la firma, instala [cosign](https://docs.sigstore.dev/cosign/system_config/installation/) y ejecuta:

```sh
cd /opt/genlayer
export version=v0.6.1 # example target; confirm it is published and approved before use
base=https://storage.googleapis.com/gh-af/genlayer-node/bin/amd64/${version}
wget ${base}/genlayer-node_${version}_SHA256SUMS ${base}/genlayer-node_${version}_SHA256SUMS.sigstore.json
cosign verify-blob \
  --bundle "genlayer-node_${version}_SHA256SUMS.sigstore.json" \
  --certificate-identity-regexp '^https://github\.com/genlayerlabs/genlayer-node/\.github/workflows/release-package\.yml@' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  "genlayer-node_${version}_SHA256SUMS"
```

## 5. Revisa la configuración de Clarke

`install.sh` escribe estos valores. Si montas el nodo a mano, estas son las líneas que lo convierten en un nodo de Clarke:

```yaml
rollup:
  genlayerchainrpcurl: https://rpc.testnet-chain.genlayer.com/
  genlayerchainwebsocketurl: wss://rpc.testnet-chain.genlayer.com/
  provider: conduit
consensus:
  consensusaddress: '0xA79dA7c238905fD0F10298cD579B0733ad1B1d0E'
  manifestpath: configs/node/protocol-manifest.json
  chainid: '4221'
  genesis: 713692
node:
  network: clarke
```

- Clarke comparte con Bradbury la cadena `4221` y sus URL de RPC. Lo único que selecciona Clarke es `consensus.consensusaddress` junto con el manifiesto.
- El nodo `v0.6.1` no reconoce Clarke a partir de la dirección, así que pon `node.network` a `clarke`. Añádelo a la sección `node:` que ya tienes; no sustituyas la sección entera, porque también contiene `node.mode`, `node.validatorWalletAddress` y `node.operatorAddress`.
- El manifiesto tiene que estar en `configs/node/protocol-manifest.json`. Para descargarlo a mano, ejecuta esto desde el directorio del nodo:

```sh
mkdir -p configs/node
curl -fsSL https://docs.genlayer.com/validators/clarke.protocol-manifest.json -o configs/node/protocol-manifest.json
```

## 6. Añade los secretos e importa la clave del operador

Ejecuta estos comandos en orden. Cada uno oculta lo que escribes y guarda el valor en `/opt/genlayer/node.env` (modo 600):

```bash
bash /root/setkey.sh        # Conduit RPC key
bash /root/setllm.sh        # OpenRouter (or other LLM) key
bash /root/setnodepass.sh   # node keystore password
bash /root/import-operator.sh /root/.genlayer/keystores/operator.json
```

`import-operator.sh` importa en la cartera del nodo el keystore del operador que creaste con la CLI. Te pedirá la contraseña que le pusiste a ese keystore en la CLI. Copia al servidor solo el keystore del operador; la clave del propietario nunca va ahí.

La guía oficial describe además otra vía: instalar directamente el archivo keystore cifrado, de modo que la contraseña de exportación no aparece en los argumentos del proceso. Consulta [Import the Operator Key](https://docs.genlayer.com/validators/setup-guide#import-the-operator-key).

## 7. Ejecuta doctor antes del primer arranque

`doctor` debe ejecutarse desde el directorio de instalación y con el mismo entorno que usará el nodo:

```bash
cd /opt/genlayer/current
set -a; . /opt/genlayer/node.env; set +a
./bin/genlayernode doctor
```

Comprueba, por este orden: la conexión con la cadena; el despliegue de consenso frente al manifiesto de protocolo de `consensus.manifestpath`; y GenVM (binarios, configuración de módulos, una llamada real a cada proveedor de LLM y el WebDriver). Desde `v0.6.0` también comprueba la participación del validador y el desbloqueo de la clave del operador.

Opciones útiles:

- `doctor --only config` revisa los archivos de configuración sin usar la red.
- `genlayernode doctor fix` aplica todas las reparaciones de una vez.
- `doctor --output json` genera un único documento JSON con un `code` y una `action` para cada hallazgo.
- `v0.6.1` añade códigos para una sincronización atascada y para eventos que llegan tarde, como `NODE_SYNC_STUCK` y `NODE_EVENTS_STALLED`.

No arranques el nodo hasta que doctor salga limpio.

## 8. Arranca el nodo y vigílalo

```bash
systemctl start genlayer-node && journalctl -u genlayer-node -f
```

El servicio arranca al encender el servidor y se reinicia si se cae. Para revisarlo más adelante:

```bash
systemctl status genlayer-node
journalctl -u genlayer-node -n 50 --no-pager
cat /root/.gl-monitor.state
genlayer staking validator-info <VALIDATOR_WALLET_ADDRESS> --network testnet-clarke
```

Las alertas en el móvil son opcionales. Instala la app [ntfy](https://ntfy.sh), suscríbete a un tema con un nombre largo y aleatorio y ejecuta:

```bash
echo your-random-topic-name > /root/.ntfy_topic
```

## 9. Salud y alertas en v0.6.1

Si estás en `v0.6.0`, actualiza a `v0.6.1`. En `v0.6.0`, una caída del proveedor o un disco lleno hacen que `/health` devuelva 503, y un bucle de reinicios guiado por ese código hace que el nodo se salte tareas y puede acarrear strikes por inactividad.

En `v0.6.1`:

- `/health` solo devuelve 503 si el bucle de sincronización está atascado, si el enrutador de eventos está atascado o si caen los dos transportes de la cadena;
- una caída del proveedor, un disco lleno o un fallo en el registro de envíos se notifican como `degraded` con HTTP 200;
- aparece el aviso `disk_filling_up` cuando faltan menos de 72 horas para que se llene el disco.

Si tus reglas de alerta o tu política de reinicio leen el código 503, revísalas. El monitor del kit vigila el servicio de systemd y la actividad del log, no `/health`, así que no le afecta. El puerto de operaciones `9153` también sirve las métricas de Prometheus:

```sh
curl -s http://localhost:9153/metrics | grep genlayer_node_
```

Más información en el [changelog](https://docs.genlayer.com/validators/changelog) y en la página de [monitorización](https://docs.genlayer.com/validators/monitoring).

## 10. Los 10 arreglos más frecuentes

### 10.1 El nodo se cierra nada más arrancar: `genvm interpreter path is stale`

La configuración de GenVM se ejecutó a través del enlace `current`, o antes de que los archivos estuvieran en su sitio definitivo. Vuelve a ejecutarla desde el directorio real de la versión:

```bash
cd /opt/genlayer/v0.6.1
python3 /opt/genlayer/v0.6.1/opt/genvm/current/bin/setup.py
systemctl restart genlayer-node
```

### 10.2 Falla la configuración de GenVM: `patchelf is not on PATH`

Las imágenes cloud de Ubuntu no incluyen `patchelf`. Ejecuta `apt-get install -y patchelf` y repite la configuración como en el punto 10.1.

### 10.3 `GenVM internal error` o `WEBDRIVER_UNAVAILABLE`

El navegador sin interfaz del contenedor `genlayer-node-webdriver` se ha colgado. Su comprobación de salud falla, pero Docker solo reinicia un contenedor cuando este termina. Reinícialo tú:

```bash
docker restart genlayer-node-webdriver
```

El watchdog del kit lo hace automáticamente cada 5 minutos.

### 10.4 `401 Unauthorized` desde el RPC de la cadena

El WebSocket del nodo necesita tu propia clave de Conduit. La CLI funciona por HTTP sin clave, y eso confunde. Comprueba que `rollup.provider` vale `conduit`, ejecuta `bash /root/setkey.sh` y reinicia el nodo.

### 10.5 Los contratos fallan y ningún LLM responde

GenVM necesita al menos una clave de proveedor de LLM que funcione. Ejecuta `bash /root/setllm.sh`, reinicia el nodo y vuelve a pasar doctor: llama a cada proveedor.

### 10.6 La recarga llegó a la cartera del propietario, pero el stake no cambió

Los fondos en la cartera del propietario son solo saldo. Deposítalos en el validador y deja unos 10 GEN en la cartera del propietario para comisiones:

```bash
genlayer staking validator-deposit <VALIDATOR_WALLET> --amount 42000gen \
  --account owner --network testnet-clarke
```

### 10.7 `validator-deposit` se queda colgado en la petición de contraseña

En algunas terminales la petición nunca acepta lo que escribes. Lee la contraseña desde un archivo que solo pueda leer root, para que no aparezca nunca en pantalla ni en el historial:

```bash
genlayer staking validator-deposit <VALIDATOR_WALLET> --amount 42000gen \
  --account owner --network testnet-clarke --password "$(cat /root/owner-password.txt)"
```

### 10.8 El validador aparece como `joined` y no como `active`

Durante la época 0 no se selecciona a ningún validador, tenga el stake que tenga. Si `validator-info` muestra un stake propio igual o superior al mínimo y ningún baneo, está todo en orden. Antes de que la red llegue a la época 2, recarga hasta el mínimo; si no, el validador no tendrá peso activo. Consulta [Epoch Zero](https://docs.genlayer.com/validators/epoch-zero).

### 10.9 SSH avisa: `REMOTE HOST IDENTIFICATION HAS CHANGED`

Es lo normal después de reconstruir un servidor. Borra la huella antigua y vuelve a conectarte:

```bash
ssh-keygen -R <SERVER_IP>
```

### 10.10 Nunca ejecutes dos nodos con la misma clave de operador

Dos nodos firmando con una misma clave de operador es doble firma. Detén el nodo antiguo antes de llevar el operador a otro servidor. El [diseño de failover](../../failover/README.md) del kit detiene el nodo principal antes de que el de reserva tome el relevo.

## 11. Más ayuda

- La [FAQ del validador de Clarke](../FAQ.md), la guía de [resolución de problemas](../TROUBLESHOOTING.md) y el [manual de operaciones](../OPERATIONS.md) de este kit (en inglés).
- La [guía oficial de instalación](https://docs.genlayer.com/validators/setup-guide).
- Los términos de esta guía siguen la [guía de investigación](https://genlayerlabs.github.io/research/) de GenLayer; consulta [GLOSSARY.md](GLOSSARY.md).

Si algún paso es incorrecto o se ha quedado desfasado, abre un issue o un pull request; consulta [README.md](README.md).
