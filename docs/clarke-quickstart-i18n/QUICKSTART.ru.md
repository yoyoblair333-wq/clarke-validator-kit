# Быстрый старт валидатора Clarke

Это руководство проведёт вас от чистого сервера Ubuntu до работающего валидатора GenLayer Clarke. Оно опирается на официальное руководство по установке на [docs.genlayer.com](https://docs.genlayer.com/validators/setup-guide) и на установочный скрипт этого набора, [`install.sh`](../../install.sh). Каждая команда ниже сверена с этими источниками и приведена без изменений.

Версии: узел `v0.6.1`, GenLayer CLI `0.40.1` или новее, Clarke в сети с chain id `4221`.

## 1. Перед началом

Понадобится сервер и кое-что на вашем собственном компьютере.

| Ресурс | Требование |
|---|---|
| Память | 16 ГБ RAM |
| CPU | 8 ядер, только AMD64 |
| Диск | 128 ГБ SSD или NVMe |
| ОС | 64-битный Linux (набор рассчитан на Ubuntu 22.04 и 24.04) |
| ПО | Docker, Python 3.10 или новее |

Официальное руководство рекомендует 128 ГБ swap. `install.sh` создаёт 16 ГБ; если место на диске есть, добавьте больше. Подробности — на странице [системных требований](https://docs.genlayer.com/validators/system-requirements).

У валидатора три адреса:

| Адрес | Что это | Где хранится |
|---|---|---|
| Владелец (owner) | Управляет стейком: вход, депозит, выход, профиль | На вашем компьютере, никогда не на сервере |
| Оператор (operator) | Подписывает действия в консенсусе | В keystore узла на сервере |
| Кошелёк валидатора (validator wallet) | Контракт, который создаётся при входе; ваша ончейн-идентичность | Ключа нет; им управляет владелец |

Установите GenLayer CLI на свой компьютер:

```bash
npm install -g genlayer@latest
genlayer --version
```

У кошельков CLI нет сид-фразы. Восстановить кошелёк можно только по файлу keystore и его паролю, поэтому сохраните резервные копии обоих где-нибудь вне сервера.

## 2. Зарегистрируйте валидатора

На своём компьютере создайте аккаунт владельца и аккаунт оператора командой `genlayer account create`. Затем посмотрите текущие параметры стейкинга в Clarke:

```bash
genlayer staking epoch-info --network testnet-clarke
```

Войдите с созданным оператором. Это должен быть аккаунт в вашем локальном CLI: CLI подписывает им доказательство владения ключом (proof of possession), и одного адреса для этого недостаточно.

```bash
genlayer staking validator-join --amount 50gen --operator <OPERATOR_ADDRESS> \
  --account owner --network testnet-clarke
```

Замените `50gen` на сумму, которую ставите. Пока Clarke находится в эпохе 0, минимум не применяется, поэтому вход с меньшей суммой проходит; но в отбор валидатор попадёт только тогда, когда его собственный стейк достигнет минимума (по умолчанию 42 000 GEN). Перед тем как вносить стейк, прочитайте [Epoch Zero](https://docs.genlayer.com/validators/epoch-zero).

Запишите адрес кошелька валидатора, который выведет команда, и проверьте его:

```bash
genlayer staking validator-info <VALIDATOR_WALLET> --network testnet-clarke
```

## 3. Получите API-ключи

- **RPC-ключ сети.** WebSocket-соединению узла с сетью нужен ваш собственный ключ. Создайте его на [app.conduit.xyz/rpc-keys](https://app.conduit.xyz/rpc-keys). Он задаётся через переменную окружения `GENLAYERNODE_ROLLUP_GENLAYERCHAINRPCKEY` — никогда не вписывайте его в URL или в `config.yaml`.
- **Ключ LLM.** GenVM нужен хотя бы один LLM-провайдер. Вспомогательный скрипт набора сохраняет ключ OpenRouter как `OPENROUTERKEY`. О других провайдерах — в разделе [настройки GenVM](https://docs.genlayer.com/validators/genvm-configuration).

## 4. Установите узел

На сервере, от root:

```bash
git clone https://github.com/yoyoblair333-wq/clarke-validator-kit.git
cd clarke-validator-kit
sudo bash install.sh <VALIDATOR_WALLET_ADDRESS> <OPERATOR_ADDRESS>
```

Что делает `install.sh`:

- ставит Docker, `python3-yaml` и `patchelf`, добавляет swap и файрвол, который пропускает только SSH;
- скачивает узел `v0.6.1` в `/opt/genlayer/v0.6.1`, проверяет контрольную сумму SHA-256 и направляет на него `/opt/genlayer/current`;
- запускает настройку GenVM из настоящего каталога версии, а не через ссылку `current`;
- записывает `configs/node/config.yaml` с параметрами Clarke и скачивает манифест протокола Clarke;
- запускает контейнер WebDriver и устанавливает systemd-сервис `genlayer-node`.

Набор проверяет контрольную сумму SHA-256, но не подпись файла с суммами. Чтобы проверить и подпись, установите [cosign](https://docs.sigstore.dev/cosign/system_config/installation/) и выполните:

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

## 5. Проверьте конфигурацию Clarke

`install.sh` записывает эти значения. Если вы настраиваете узел вручную, именно эти строки делают его узлом Clarke:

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

- Clarke работает в той же сети `4221`, что и Bradbury, и использует те же RPC-адреса. Выбирают именно Clarke только `consensus.consensusaddress` и манифест.
- Узел `v0.6.1` не распознаёт Clarke по адресу, поэтому задайте `node.network` равным `clarke`. Добавьте этот ключ в уже существующую секцию `node:` — не заменяйте секцию целиком, ведь в ней ещё лежат `node.mode`, `node.validatorWalletAddress` и `node.operatorAddress`.
- Манифест должен лежать в `configs/node/protocol-manifest.json`. Чтобы скачать его вручную, выполните из каталога узла:

```sh
mkdir -p configs/node
curl -fsSL https://docs.genlayer.com/validators/clarke.protocol-manifest.json -o configs/node/protocol-manifest.json
```

## 6. Добавьте секреты и импортируйте ключ оператора

Выполните по порядку. Каждый запрос скрывает ввод, а все значения попадают в `/opt/genlayer/node.env` (права 600):

```bash
bash /root/setkey.sh        # Conduit RPC key
bash /root/setllm.sh        # OpenRouter (or other LLM) key
bash /root/setnodepass.sh   # node keystore password
bash /root/import-operator.sh /root/.genlayer/keystores/operator.json
```

`import-operator.sh` импортирует в кошелёк узла keystore оператора, созданный в CLI. Скрипт спросит пароль, который вы задали этому keystore в CLI. Копируйте на сервер только keystore оператора; ключ владельца туда не попадает никогда.

В официальном руководстве есть и второй способ: установить зашифрованный файл keystore напрямую, тогда пароль экспорта не появляется в аргументах процесса. См. [Import the Operator Key](https://docs.genlayer.com/validators/setup-guide#import-the-operator-key).

## 7. Запустите doctor перед первым стартом

`doctor` нужно запускать из каталога установки и с тем же окружением, с которым будет работать узел:

```bash
cd /opt/genlayer/current
set -a; . /opt/genlayer/node.env; set +a
./bin/genlayernode doctor
```

Он проверяет по очереди: связь с сетью; развёртывание консенсуса на соответствие манифесту протокола из `consensus.manifestpath`; и GenVM (бинарники, конфигурацию модулей, живой запрос к каждому LLM-провайдеру и WebDriver). Начиная с `v0.6.0` он также проверяет участие валидатора и разблокировку ключа оператора.

Полезные варианты:

- `doctor --only config` проверяет файлы конфигурации без обращения к сети.
- `genlayernode doctor fix` выполняет все исправления за один запуск.
- `doctor --output json` выдаёт один JSON-документ, где у каждой находки есть `code` и `action`.
- В `v0.6.1` появились коды для зависшей синхронизации и запаздывающей доставки событий, например `NODE_SYNC_STUCK` и `NODE_EVENTS_STALLED`.

Не запускайте узел, пока doctor не пройдёт без ошибок.

## 8. Запустите узел и следите за ним

```bash
systemctl start genlayer-node && journalctl -u genlayer-node -f
```

Сервис стартует при загрузке и перезапускается после падения. Чтобы проверить его позже:

```bash
systemctl status genlayer-node
journalctl -u genlayer-node -n 50 --no-pager
cat /root/.gl-monitor.state
genlayer staking validator-info <VALIDATOR_WALLET_ADDRESS> --network testnet-clarke
```

Уведомления на телефон — по желанию. Установите приложение [ntfy](https://ntfy.sh), подпишитесь на тему с длинным случайным названием и выполните:

```bash
echo your-random-topic-name > /root/.ntfy_topic
```

## 9. Проверка здоровья и алерты в v0.6.1

Если у вас `v0.6.0`, обновитесь до `v0.6.1`. В `v0.6.0` сбой провайдера или заполненный диск заставляют `/health` возвращать 503, а цикл перезапусков по этому коду приводит к пропуску обязанностей и может принести страйки за простой.

В `v0.6.1`:

- `/health` возвращает 503 только при зависшем цикле синхронизации, зависшем маршрутизаторе событий или когда отказали оба транспорта к сети;
- сбой провайдера, заполненный диск или ошибка журнала отправок отображаются как `degraded` с HTTP 200;
- предупреждение `disk_filling_up` появляется, когда до заполнения диска остаётся меньше 72 часов.

Если ваши правила алертов или политика перезапуска опираются на код 503, пересмотрите их. Монитор этого набора следит за systemd-сервисом и активностью журнала, а не за `/health`, так что его это не затрагивает. Порт операций `9153` также отдаёт метрики Prometheus:

```sh
curl -s http://localhost:9153/metrics | grep genlayer_node_
```

Подробнее — в [журнале изменений](https://docs.genlayer.com/validators/changelog) и на странице [мониторинга](https://docs.genlayer.com/validators/monitoring).

## 10. Десять частых проблем и их решения

### 10.1 Узел сразу завершается: `genvm interpreter path is stale`

Настройку GenVM запустили через ссылку `current` или до того, как файлы оказались на своём окончательном месте. Запустите её заново из настоящего каталога версии:

```bash
cd /opt/genlayer/v0.6.1
python3 /opt/genlayer/v0.6.1/opt/genvm/current/bin/setup.py
systemctl restart genlayer-node
```

### 10.2 Настройка GenVM падает: `patchelf is not on PATH`

В облачных образах Ubuntu нет `patchelf`. Выполните `apt-get install -y patchelf` и повторите настройку, как в пункте 10.1.

### 10.3 `GenVM internal error` или `WEBDRIVER_UNAVAILABLE`

Завис headless-браузер в контейнере `genlayer-node-webdriver`. Его проверка здоровья проваливается, но Docker перезапускает контейнер только тогда, когда тот завершается. Перезапустите его вручную:

```bash
docker restart genlayer-node-webdriver
```

Watchdog из набора проверяет это каждые 5 минут и перезапускает контейнер сам.

### 10.4 `401 Unauthorized` от RPC сети

WebSocket узла требует вашего собственного ключа Conduit. CLI работает по HTTP и без ключа, что и сбивает с толку. Убедитесь, что `rollup.provider` равен `conduit`, выполните `bash /root/setkey.sh` и перезапустите узел.

### 10.5 Контракты падают, ни одна LLM не отвечает

GenVM нужен хотя бы один рабочий ключ LLM-провайдера. Выполните `bash /root/setllm.sh`, перезапустите узел и снова прогоните doctor: он обращается к каждому провайдеру.

### 10.6 Пополнение пришло на кошелёк владельца, а стейк не изменился

Средства на кошельке владельца — это просто баланс. Внесите их в валидатора и оставьте на кошельке владельца около 10 GEN на комиссии:

```bash
genlayer staking validator-deposit <VALIDATOR_WALLET> --amount 42000gen \
  --account owner --network testnet-clarke
```

### 10.7 `validator-deposit` зависает на запросе пароля

В некоторых терминалах запрос так и не принимает ввод. Читайте пароль из файла, доступного только root, — тогда он не появится ни на экране, ни в истории команд:

```bash
genlayer staking validator-deposit <VALIDATOR_WALLET> --amount 42000gen \
  --account owner --network testnet-clarke --password "$(cat /root/owner-password.txt)"
```

### 10.8 Валидатор в статусе `joined`, а не `active`

В эпохе 0 ни один валидатор не выбирается, каким бы ни был его стейк. Если `validator-info` показывает собственный стейк не ниже минимума и отсутствие бана, всё в порядке. До того как сеть перейдёт в эпоху 2, доведите стейк до минимума, иначе у валидатора не будет активного веса. См. [Epoch Zero](https://docs.genlayer.com/validators/epoch-zero).

### 10.9 SSH пишет `REMOTE HOST IDENTIFICATION HAS CHANGED`

После пересоздания сервера это ожидаемо. Удалите старый отпечаток и подключитесь снова:

```bash
ssh-keygen -R <SERVER_IP>
```

### 10.10 Никогда не запускайте два узла с одним ключом оператора

Два узла, подписывающие одним ключом оператора, — это двойная подпись. Остановите старый узел, прежде чем переносить оператора на новый сервер. [Схема отказоустойчивости](../../failover/README.md) из набора останавливает основной узел до того, как резервный берёт работу на себя.

## 11. Где ещё найти помощь

- [FAQ валидатора Clarke](../FAQ.md), [устранение неполадок](../TROUBLESHOOTING.md) и [регламент эксплуатации](../OPERATIONS.md) в этом наборе (на английском).
- Официальное [руководство по установке](https://docs.genlayer.com/validators/setup-guide).
- Термины в этом руководстве согласованы с [исследовательским гидом](https://genlayerlabs.github.io/research/) GenLayer; см. [GLOSSARY.md](GLOSSARY.md).

Если какой-то шаг неверен или устарел, откройте issue или pull request; подробности — в [README.md](README.md).
