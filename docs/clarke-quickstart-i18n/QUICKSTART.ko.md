# Clarke 검증자 빠른 시작

이 가이드는 새로 만든 Ubuntu 서버를 실제로 동작하는 GenLayer Clarke 검증자로 만드는 과정을 안내합니다. [docs.genlayer.com](https://docs.genlayer.com/validators/setup-guide)의 공식 설치 가이드와 이 키트의 설치 스크립트 [`install.sh`](../../install.sh)를 바탕으로 합니다. 아래의 모든 명령은 이 출처들과 대조해 검증했으며, 한 글자도 바꾸지 않고 그대로 옮겼습니다.

대상 버전: 노드 `v0.6.1`, GenLayer CLI `0.40.1` 이상, 체인 `4221` 위의 Clarke.

## 1. 시작하기 전에

서버 한 대와, 본인 컴퓨터에서 준비할 몇 가지가 필요합니다.

| 자원 | 요구 사항 |
|---|---|
| 메모리 | 16 GB RAM |
| CPU | 8코어, AMD64 전용 |
| 디스크 | 128 GB SSD 또는 NVMe |
| 운영체제 | 64비트 Linux (이 키트는 Ubuntu 22.04와 24.04를 대상으로 합니다) |
| 소프트웨어 | Docker, Python 3.10 이상 |

공식 가이드는 128 GB의 스왑을 권장합니다. `install.sh`는 16 GB를 만들므로, 디스크 여유가 있다면 더 늘리세요. 자세한 내용은 [시스템 요구 사항](https://docs.genlayer.com/validators/system-requirements) 페이지에 있습니다.

검증자는 세 개의 주소를 사용합니다.

| 주소 | 역할 | 보관 위치 |
|---|---|---|
| 소유자(owner) | 스테이크를 관리합니다: 가입, 예치, 탈퇴, 신원 정보 | 본인 컴퓨터. 서버에는 절대 두지 않습니다 |
| 운영자(operator) | 합의 업무에 서명합니다 | 서버에 있는 노드의 keystore |
| 검증자 지갑(validator wallet) | 가입할 때 생성되는 컨트랙트로, 온체인 신원입니다 | 키가 없으며 소유자가 관리합니다 |

본인 컴퓨터에 GenLayer CLI를 설치합니다.

```bash
npm install -g genlayer@latest
genlayer --version
```

CLI 지갑에는 시드 문구가 없습니다. 지갑을 복구하는 유일한 방법은 keystore 파일과 그 비밀번호뿐이므로, 둘 다 서버가 아닌 곳에 백업해 두세요.

## 2. 검증자 등록

본인 컴퓨터에서 `genlayer account create`로 소유자 계정과 운영자 계정을 하나씩 만듭니다. 그다음 Clarke의 현재 스테이킹 값을 확인합니다.

```bash
genlayer staking epoch-info --network testnet-clarke
```

방금 만든 운영자로 가입합니다. CLI가 이 계정으로 소유 증명(proof of possession)에 서명하기 때문에, 운영자는 반드시 로컬 CLI에 있는 계정이어야 합니다. 주소만으로는 부족합니다.

```bash
genlayer staking validator-join --amount 50gen --operator <OPERATOR_ADDRESS> \
  --account owner --network testnet-clarke
```

`50gen`은 실제로 스테이킹할 수량으로 바꾸세요. Clarke가 0 에포크에 있는 동안에는 최소 금액이 적용되지 않으므로 적은 금액으로도 가입됩니다. 다만 검증자는 자기 스테이크가 최소 금액(기본값 42,000 GEN)에 도달해야 선택됩니다. 스테이킹 전에 [Epoch Zero](https://docs.genlayer.com/validators/epoch-zero)를 읽어 보세요.

명령이 출력한 검증자 지갑 주소를 적어 두고 확인합니다.

```bash
genlayer staking validator-info <VALIDATOR_WALLET> --network testnet-clarke
```

## 3. API 키 준비

- **체인 RPC 키.** 노드가 체인과 맺는 WebSocket 연결에는 본인 키가 필요합니다. [app.conduit.xyz/rpc-keys](https://app.conduit.xyz/rpc-keys)에서 만드세요. 이 키는 환경 변수 `GENLAYERNODE_ROLLUP_GENLAYERCHAINRPCKEY`로 넣으며, URL이나 `config.yaml`에는 절대 넣지 않습니다.
- **LLM 키.** GenVM에는 LLM 제공자가 하나 이상 필요합니다. 키트의 도우미 스크립트는 OpenRouter 키를 `OPENROUTERKEY`로 저장합니다. 다른 제공자는 [GenVM 설정](https://docs.genlayer.com/validators/genvm-configuration)을 참고하세요.

## 4. 노드 설치

서버에서 root로 실행합니다.

```bash
git clone https://github.com/yoyoblair333-wq/clarke-validator-kit.git
cd clarke-validator-kit
sudo bash install.sh <VALIDATOR_WALLET_ADDRESS> <OPERATOR_ADDRESS>
```

`install.sh`는 다음 작업을 합니다.

- Docker, `python3-yaml`, `patchelf`를 설치하고, 스왑과 SSH만 허용하는 방화벽을 추가합니다.
- 노드 `v0.6.1`을 `/opt/genlayer/v0.6.1`에 내려받아 SHA-256 체크섬을 확인한 뒤, `/opt/genlayer/current`가 이 디렉터리를 가리키게 합니다.
- GenVM 설정을 `current` 링크가 아닌 실제 버전 디렉터리에서 실행합니다.
- Clarke 값으로 `configs/node/config.yaml`을 작성하고 Clarke 프로토콜 매니페스트를 내려받습니다.
- WebDriver 컨테이너를 시작하고 systemd 서비스 `genlayer-node`를 설치합니다.

키트는 SHA-256 체크섬은 확인하지만, 체크섬 파일의 서명은 확인하지 않습니다. 서명까지 검증하려면 [cosign](https://docs.sigstore.dev/cosign/system_config/installation/)을 설치하고 다음을 실행하세요.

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

## 5. Clarke 설정 확인

`install.sh`가 아래 값을 기록합니다. 노드를 직접 구성한다면, 노드를 Clarke 노드로 만드는 것이 바로 이 줄들입니다.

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

- Clarke는 Bradbury와 체인 `4221` 및 RPC 주소를 함께 씁니다. Clarke를 선택하는 것은 `consensus.consensusaddress`와 매니페스트뿐입니다.
- 노드 `v0.6.1`은 주소만으로 Clarke를 알아보지 못하므로 `node.network`를 `clarke`로 설정하세요. 이 값은 기존 `node:` 섹션에 추가해야 합니다. 그 섹션에는 `node.mode`, `node.validatorWalletAddress`, `node.operatorAddress`도 들어 있으니 섹션 전체를 바꾸지 마세요.
- 매니페스트는 `configs/node/protocol-manifest.json`에 있어야 합니다. 직접 내려받으려면 노드 디렉터리에서 다음을 실행합니다.

```sh
mkdir -p configs/node
curl -fsSL https://docs.genlayer.com/validators/clarke.protocol-manifest.json -o configs/node/protocol-manifest.json
```

## 6. 비밀 값 입력과 운영자 키 가져오기

아래 명령을 순서대로 실행합니다. 각 프롬프트는 입력 내용을 화면에 보여 주지 않으며, 모든 값은 `/opt/genlayer/node.env`(권한 600)에 저장됩니다.

```bash
bash /root/setkey.sh        # Conduit RPC key
bash /root/setllm.sh        # OpenRouter (or other LLM) key
bash /root/setnodepass.sh   # node keystore password
bash /root/import-operator.sh /root/.genlayer/keystores/operator.json
```

`import-operator.sh`는 CLI로 만든 운영자 keystore를 노드 지갑으로 가져옵니다. 이때 CLI에서 그 keystore에 설정한 비밀번호를 묻습니다. 서버에는 운영자 keystore만 복사하고, 소유자 키는 절대 올리지 마세요.

공식 가이드에는 다른 방법도 있습니다. 암호화된 keystore 파일을 직접 설치하는 방식으로, 내보내기 비밀번호가 프로세스 인자에 드러나지 않습니다. [Import the Operator Key](https://docs.genlayer.com/validators/setup-guide#import-the-operator-key)를 참고하세요.

## 7. 첫 시작 전에 doctor 실행

`doctor`는 설치 디렉터리에서, 노드가 사용할 것과 같은 환경으로 실행해야 합니다.

```bash
cd /opt/genlayer/current
set -a; . /opt/genlayer/node.env; set +a
./bin/genlayernode doctor
```

점검 순서는 다음과 같습니다. 체인 연결, `consensus.manifestpath`에 있는 프로토콜 매니페스트와 합의 배포의 일치 여부, 그리고 GenVM(바이너리, 모듈 설정, 각 LLM 제공자에 대한 실제 호출, WebDriver)입니다. `v0.6.0`부터는 검증자 참여 상태와 운영자 키 잠금 해제도 확인합니다.

유용한 옵션:

- `doctor --only config`는 네트워크 없이 설정 파일만 점검합니다.
- `genlayernode doctor fix`는 모든 복구 작업을 한 번에 실행합니다.
- `doctor --output json`은 발견 항목마다 `code`와 `action`이 담긴 JSON 문서 하나를 출력합니다.
- `v0.6.1`에는 동기화 정체와 이벤트 전달 지연을 알리는 코드가 추가되었습니다. 예: `NODE_SYNC_STUCK`, `NODE_EVENTS_STALLED`.

doctor가 문제없이 통과하기 전에는 노드를 시작하지 마세요.

## 8. 노드 시작과 모니터링

```bash
systemctl start genlayer-node && journalctl -u genlayer-node -f
```

서비스는 부팅 시 자동으로 시작되고, 비정상 종료되면 다시 시작됩니다. 나중에 상태를 확인하려면:

```bash
systemctl status genlayer-node
journalctl -u genlayer-node -n 50 --no-pager
cat /root/.gl-monitor.state
genlayer staking validator-info <VALIDATOR_WALLET_ADDRESS> --network testnet-clarke
```

휴대폰 알림은 선택 사항입니다. [ntfy](https://ntfy.sh) 앱을 설치하고, 길고 무작위한 이름의 토픽을 구독한 뒤 다음을 실행하세요.

```bash
echo your-random-topic-name > /root/.ntfy_topic
```

## 9. v0.6.1의 상태 점검과 알림

`v0.6.0`을 쓰고 있다면 `v0.6.1`로 업그레이드하세요. `v0.6.0`에서는 제공자 장애나 디스크 가득 참 때문에 `/health`가 503을 반환하고, 이 코드에 따라 재시작을 반복하면 업무를 놓치고 비활동 경고(idleness strike)를 받을 수 있습니다.

`v0.6.1`에서는:

- `/health`가 503을 반환하는 경우는 동기화 루프 정체, 이벤트 라우터 정체, 또는 체인 연결 두 개가 모두 끊긴 경우뿐입니다.
- 제공자 장애, 디스크 가득 참, 제출 원장 실패는 HTTP 200과 함께 `degraded`로 보고됩니다.
- 디스크가 72시간 안에 가득 찰 것으로 보이면 `disk_filling_up` 경고가 표시됩니다.

알림 규칙이나 재시작 정책이 503 코드를 기준으로 한다면 다시 검토하세요. 키트의 모니터는 `/health`가 아니라 systemd 서비스와 로그 활동을 보므로 영향을 받지 않습니다. 운영 포트 `9153`에서는 Prometheus 지표도 제공합니다.

```sh
curl -s http://localhost:9153/metrics | grep genlayer_node_
```

자세한 내용은 [변경 기록](https://docs.genlayer.com/validators/changelog)과 [모니터링](https://docs.genlayer.com/validators/monitoring) 페이지를 참고하세요.

## 10. 자주 겪는 문제 10가지와 해결법

### 10.1 노드가 바로 종료됨: `genvm interpreter path is stale`

GenVM 설정을 `current` 링크를 통해 실행했거나, 파일이 최종 위치로 옮겨지기 전에 실행한 경우입니다. 실제 버전 디렉터리에서 다시 실행하세요.

```bash
cd /opt/genlayer/v0.6.1
python3 /opt/genlayer/v0.6.1/opt/genvm/current/bin/setup.py
systemctl restart genlayer-node
```

### 10.2 GenVM 설정 실패: `patchelf is not on PATH`

Ubuntu 클라우드 이미지에는 `patchelf`가 없습니다. `apt-get install -y patchelf`를 실행한 뒤 10.1처럼 설정을 다시 실행하세요.

### 10.3 `GenVM internal error` 또는 `WEBDRIVER_UNAVAILABLE`

`genlayer-node-webdriver` 컨테이너 안의 헤드리스 브라우저가 멈춘 상태입니다. 상태 점검은 계속 실패하지만, Docker는 컨테이너가 종료될 때만 다시 시작합니다. 직접 재시작하세요.

```bash
docker restart genlayer-node-webdriver
```

키트의 워치독은 5분마다 이를 확인하고 필요하면 자동으로 재시작합니다.

### 10.4 체인 RPC에서 `401 Unauthorized`

노드의 WebSocket에는 본인의 Conduit 키가 필요합니다. CLI는 키 없이도 HTTP로 동작하기 때문에 헷갈리기 쉽습니다. `rollup.provider`가 `conduit`인지 확인하고, `bash /root/setkey.sh`를 실행한 다음 노드를 재시작하세요.

### 10.5 컨트랙트가 실패하고 어떤 LLM도 응답하지 않음

GenVM에는 동작하는 LLM 제공자 키가 하나 이상 있어야 합니다. `bash /root/setllm.sh`를 실행하고 노드를 재시작한 뒤 doctor를 다시 실행하세요. doctor가 제공자를 하나씩 호출해 봅니다.

### 10.6 충전한 GEN이 소유자 지갑에 들어왔는데 스테이크가 그대로임

소유자 지갑에 있는 자금은 잔액일 뿐입니다. 검증자에 예치하고, 수수료용으로 소유자 지갑에 10 GEN 정도를 남겨 두세요.

```bash
genlayer staking validator-deposit <VALIDATOR_WALLET> --amount 42000gen \
  --account owner --network testnet-clarke
```

### 10.7 `validator-deposit`가 비밀번호 입력에서 멈춤

일부 터미널에서는 이 프롬프트가 입력을 전혀 받지 않습니다. root만 읽을 수 있는 파일에서 비밀번호를 읽으면 화면에도, 셸 기록에도 남지 않습니다.

```bash
genlayer staking validator-deposit <VALIDATOR_WALLET> --amount 42000gen \
  --account owner --network testnet-clarke --password "$(cat /root/owner-password.txt)"
```

### 10.8 검증자가 `active`가 아니라 `joined`로 표시됨

0 에포크 동안에는 스테이크가 얼마든 어떤 검증자도 선택되지 않습니다. `validator-info`에서 자기 스테이크가 최소 금액 이상이고 차단(ban) 상태가 아니라면 준비가 끝난 것입니다. 네트워크가 2 에포크에 들어가기 전에 최소 금액까지 채워 두세요. 그렇지 않으면 검증자의 활성 가중치가 0이 됩니다. [Epoch Zero](https://docs.genlayer.com/validators/epoch-zero)를 참고하세요.

### 10.9 SSH가 `REMOTE HOST IDENTIFICATION HAS CHANGED`를 표시함

서버를 다시 만든 뒤라면 정상입니다. 이전 지문을 지우고 다시 접속하세요.

```bash
ssh-keygen -R <SERVER_IP>
```

### 10.10 같은 운영자 키로 노드 두 개를 절대 동시에 돌리지 마세요

두 노드가 하나의 운영자 키로 서명하면 이중 서명이 됩니다. 운영자를 새 서버로 옮기기 전에 기존 노드를 먼저 멈추세요. 키트의 [페일오버 설계](../../failover/README.md)는 대기 노드가 넘겨받기 전에 주 노드를 먼저 멈춥니다.

## 11. 더 많은 도움말

- 이 키트의 [Clarke 검증자 FAQ](../FAQ.md), [문제 해결](../TROUBLESHOOTING.md), [운영 런북](../OPERATIONS.md) (영어).
- 공식 [설치 가이드](https://docs.genlayer.com/validators/setup-guide).
- 이 가이드의 용어는 GenLayer [연구 가이드](https://genlayerlabs.github.io/research/)를 따릅니다. [GLOSSARY.md](GLOSSARY.md)를 참고하세요.

잘못되었거나 오래된 단계가 있다면 issue나 pull request를 열어 주세요. [README.md](README.md)를 참고하세요.
