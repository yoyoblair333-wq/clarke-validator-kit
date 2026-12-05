# Clarke 验证者快速上手

本指南带你从一台全新的 Ubuntu 服务器开始，一直到 GenLayer Clarke 验证者正常运行。内容依据 [docs.genlayer.com](https://docs.genlayer.com/validators/setup-guide) 上的官方安装指南，以及本工具包的安装脚本 [`install.sh`](../../install.sh)。下文每一条命令都已对照上述来源核验，原样照录，未作任何改动。

适用版本：节点 `v0.6.1`，GenLayer CLI `0.40.1` 或更高版本，Clarke 运行在链 `4221` 上。

## 1. 开始之前

你需要一台服务器，另外在自己的电脑上准备几样东西。

| 资源 | 要求 |
|---|---|
| 内存 | 16 GB RAM |
| CPU | 8 核，仅限 AMD64 |
| 磁盘 | 128 GB SSD 或 NVMe |
| 操作系统 | 64 位 Linux（本工具包面向 Ubuntu 22.04 和 24.04） |
| 软件 | Docker、Python 3.10 或更高版本 |

官方指南建议配置 128 GB 交换空间（swap）。`install.sh` 只创建 16 GB；如果磁盘充裕，可以自行加大。完整说明见[系统要求](https://docs.genlayer.com/validators/system-requirements)页面。

一个验证者会用到三个地址：

| 地址 | 是什么 | 放在哪里 |
|---|---|---|
| 所有者（owner） | 掌管质押：加入、存入、退出、身份信息 | 你自己的电脑，绝不放在服务器上 |
| 运营者（operator） | 为共识任务签名 | 服务器上节点的 keystore |
| 验证者钱包（validator wallet） | 加入时创建的合约，是你的链上身份 | 没有私钥，由所有者控制 |

在自己的电脑上安装 GenLayer CLI：

```bash
npm install -g genlayer@latest
genlayer --version
```

CLI 钱包没有助记词。恢复钱包的唯一办法是 keystore 文件加上它的密码，所以两者都要备份，并且备份不能只放在服务器上。

## 2. 注册验证者

在自己的电脑上，用 `genlayer account create` 分别创建一个所有者账户和一个运营者账户。然后查看 Clarke 当前的质押参数：

```bash
genlayer staking epoch-info --network testnet-clarke
```

用刚创建的运营者账户加入。这个运营者必须是你本地 CLI 里的账户，因为 CLI 要用它签署一份持有证明（proof of possession）；只提供地址是不够的。

```bash
genlayer staking validator-join --amount 50gen --operator <OPERATOR_ADDRESS> \
  --account owner --network testnet-clarke
```

把 `50gen` 换成你实际要质押的数量。Clarke 还处在第 0 纪元时不强制最低质押，所以小额加入也会被接受；但只有当自有质押达到最低要求（默认 42,000 GEN）后，验证者才会被选中。质押前请先阅读 [Epoch Zero](https://docs.genlayer.com/validators/epoch-zero)。

记下命令输出的验证者钱包地址，然后查询确认：

```bash
genlayer staking validator-info <VALIDATOR_WALLET> --network testnet-clarke
```

## 3. 准备 API 密钥

- **链 RPC 密钥。** 节点与链之间的 WebSocket 连接需要你自己的密钥，可在 [app.conduit.xyz/rpc-keys](https://app.conduit.xyz/rpc-keys) 创建。它要放在环境变量 `GENLAYERNODE_ROLLUP_GENLAYERCHAINRPCKEY` 中，绝不能写进 URL，也不能写进 `config.yaml`。
- **LLM 密钥。** GenVM 至少需要一个 LLM 服务商。本工具包的辅助脚本会把 OpenRouter 密钥保存为 `OPENROUTERKEY`。其他服务商请参阅 [GenVM 配置](https://docs.genlayer.com/validators/genvm-configuration)。

## 4. 安装节点

在服务器上以 root 身份运行：

```bash
git clone https://github.com/yoyoblair333-wq/clarke-validator-kit.git
cd clarke-validator-kit
sudo bash install.sh <VALIDATOR_WALLET_ADDRESS> <OPERATOR_ADDRESS>
```

`install.sh` 会完成以下工作：

- 安装 Docker、`python3-yaml` 和 `patchelf`，添加 swap，并配置只放行 SSH 的防火墙；
- 把节点 `v0.6.1` 下载到 `/opt/genlayer/v0.6.1`，校验 SHA-256 校验和，再让 `/opt/genlayer/current` 指向它；
- 在真实的版本目录中运行 GenVM 设置，而不是通过 `current` 链接运行；
- 写入带有 Clarke 参数的 `configs/node/config.yaml`，并下载 Clarke 协议清单；
- 启动 WebDriver 容器，并安装 systemd 服务 `genlayer-node`。

本工具包会校验 SHA-256 校验和，但不校验校验和文件上的签名。如果还想验证签名，请安装 [cosign](https://docs.sigstore.dev/cosign/system_config/installation/)，然后运行：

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

## 5. 检查 Clarke 配置

`install.sh` 会写入下面这些值。如果你手动搭建节点，正是这几行让它成为 Clarke 节点：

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

- Clarke 与 Bradbury 共用链 `4221` 及其 RPC 地址。决定连到 Clarke 的，只有 `consensus.consensusaddress` 和协议清单。
- 节点 `v0.6.1` 无法根据合约地址识别出 Clarke，所以要把 `node.network` 设为 `clarke`。把这一项加到你现有的 `node:` 段里，不要整段替换，因为该段还包含 `node.mode`、`node.validatorWalletAddress` 和 `node.operatorAddress`。
- 协议清单必须放在 `configs/node/protocol-manifest.json`。如需手动下载，请在节点目录下运行：

```sh
mkdir -p configs/node
curl -fsSL https://docs.genlayer.com/validators/clarke.protocol-manifest.json -o configs/node/protocol-manifest.json
```

## 6. 写入密钥并导入运营者私钥

按顺序运行以下命令。每个提示都会隐藏你的输入，所有值都保存在 `/opt/genlayer/node.env`（权限 600）中：

```bash
bash /root/setkey.sh        # Conduit RPC key
bash /root/setllm.sh        # OpenRouter (or other LLM) key
bash /root/setnodepass.sh   # node keystore password
bash /root/import-operator.sh /root/.genlayer/keystores/operator.json
```

`import-operator.sh` 会把你用 CLI 创建的运营者 keystore 导入节点钱包，过程中会要求输入你在 CLI 里为该 keystore 设置的密码。只把运营者 keystore 复制到服务器上；所有者私钥绝不能放到那里。

官方指南还介绍了另一种方式：直接安装加密的 keystore 文件，这样导出密码不会出现在进程参数里。详见 [Import the Operator Key](https://docs.genlayer.com/validators/setup-guide#import-the-operator-key)。

## 7. 首次启动前运行 doctor

`doctor` 必须在安装目录中运行，并使用与节点运行时相同的环境：

```bash
cd /opt/genlayer/current
set -a; . /opt/genlayer/node.env; set +a
./bin/genlayernode doctor
```

它依次检查：与链的连接；对照 `consensus.manifestpath` 处的协议清单检查共识部署；以及 GenVM（二进制文件、模块配置、对每个 LLM 服务商的实时调用，还有 WebDriver）。从 `v0.6.0` 起，它还会检查验证者的参与状态和运营者私钥能否解锁。

常用选项：

- `doctor --only config` 不联网，只检查配置文件。
- `genlayernode doctor fix` 一次性执行全部修复。
- `doctor --output json` 输出一份 JSON 文档，每条检查结果都带有 `code` 和 `action`。
- `v0.6.1` 新增了表示同步卡住、事件投递延迟的代码，例如 `NODE_SYNC_STUCK` 和 `NODE_EVENTS_STALLED`。

doctor 全部通过之前，不要启动节点。

## 8. 启动节点并观察运行情况

```bash
systemctl start genlayer-node && journalctl -u genlayer-node -f
```

该服务会开机自启，崩溃后自动重启。之后想查看状态时运行：

```bash
systemctl status genlayer-node
journalctl -u genlayer-node -n 50 --no-pager
cat /root/.gl-monitor.state
genlayer staking validator-info <VALIDATOR_WALLET_ADDRESS> --network testnet-clarke
```

手机提醒是可选的。安装 [ntfy](https://ntfy.sh) 应用，订阅一个足够长的随机主题名，然后运行：

```bash
echo your-random-topic-name > /root/.ntfy_topic
```

## 9. v0.6.1 中的健康检查与告警

如果你还在用 `v0.6.0`，请升级到 `v0.6.1`。在 `v0.6.0` 上，服务商故障或磁盘写满都会让 `/health` 返回 503；如果重启策略依据这个状态码反复重启，节点就会错过任务，还可能因此吃到怠工警告（idleness strike）。

在 `v0.6.1` 中：

- 只有同步循环卡住、事件路由卡住，或两条链路连接都断开时，`/health` 才返回 503；
- 服务商故障、磁盘写满或提交记录出错时，会以 HTTP 200 报告 `degraded`；
- 磁盘预计在 72 小时内写满时，会出现 `disk_filling_up` 警告。

如果你的告警规则或重启策略读取的是 503 状态码，请重新检查。本工具包的监控脚本看的是 systemd 服务状态和日志活动，而不是 `/health`，因此不受影响。运维端口 `9153` 还提供 Prometheus 指标：

```sh
curl -s http://localhost:9153/metrics | grep genlayer_node_
```

详见[更新日志](https://docs.genlayer.com/validators/changelog)和[监控](https://docs.genlayer.com/validators/monitoring)页面。

## 10. 十个最常见问题的解决办法

### 10.1 节点一启动就退出：`genvm interpreter path is stale`

GenVM 设置是通过 `current` 链接运行的，或者是在文件放到最终位置之前运行的。请在真实的版本目录中重新运行：

```bash
cd /opt/genlayer/v0.6.1
python3 /opt/genlayer/v0.6.1/opt/genvm/current/bin/setup.py
systemctl restart genlayer-node
```

### 10.2 GenVM 设置失败：`patchelf is not on PATH`

Ubuntu 云镜像默认不带 `patchelf`。先运行 `apt-get install -y patchelf`，再按 10.1 重新执行设置。

### 10.3 `GenVM internal error` 或 `WEBDRIVER_UNAVAILABLE`

`genlayer-node-webdriver` 容器里的无头浏览器卡死了。它的健康检查一直失败，但 Docker 只会在容器退出时才重启它。手动重启：

```bash
docker restart genlayer-node-webdriver
```

本工具包的看门狗脚本每 5 分钟检查一次，发现问题会自动重启它。

### 10.4 链 RPC 返回 `401 Unauthorized`

节点的 WebSocket 需要你自己的 Conduit 密钥。CLI 走 HTTP 不需要密钥也能用，所以这个问题容易让人摸不着头脑。确认 `rollup.provider` 的值是 `conduit`，运行 `bash /root/setkey.sh`，然后重启节点。

### 10.5 合约执行失败，没有任何 LLM 响应

GenVM 至少需要一个可用的 LLM 服务商密钥。运行 `bash /root/setllm.sh`，重启节点，再运行一次 doctor：它会逐个调用服务商进行测试。

### 10.6 补充的 GEN 到了所有者钱包，质押却没有变化

所有者钱包里的资金只是余额。需要把它们存入验证者，并在所有者钱包里留大约 10 GEN 作手续费：

```bash
genlayer staking validator-deposit <VALIDATOR_WALLET> --amount 42000gen \
  --account owner --network testnet-clarke
```

### 10.7 `validator-deposit` 卡在输入密码的提示上

在某些终端里，这个提示永远接收不到输入。可以从一个只有 root 能读取的文件中读入密码，这样密码既不会显示在屏幕上，也不会留在命令历史里：

```bash
genlayer staking validator-deposit <VALIDATOR_WALLET> --amount 42000gen \
  --account owner --network testnet-clarke --password "$(cat /root/owner-password.txt)"
```

### 10.8 验证者显示为 `joined`，而不是 `active`

在第 0 纪元，无论质押多少，都不会有验证者被选中。只要 `validator-info` 显示自有质押不低于最低要求、且没有被封禁，就一切正常。在网络进入第 2 纪元之前，要把质押补足到最低要求，否则验证者没有有效权重。参见 [Epoch Zero](https://docs.genlayer.com/validators/epoch-zero)。

### 10.9 SSH 提示 `REMOTE HOST IDENTIFICATION HAS CHANGED`

重建服务器之后出现这个提示是正常的。删除旧的指纹后重新连接：

```bash
ssh-keygen -R <SERVER_IP>
```

### 10.10 绝不要用同一个运营者私钥同时运行两个节点

两个节点用同一个运营者私钥签名，就是双重签名。把运营者迁移到新服务器之前，先停掉旧节点。本工具包的[故障切换方案](../../failover/README.md)会先停掉主节点，备用节点才接管。

## 11. 更多帮助

- 本工具包的 [Clarke 验证者常见问题](../FAQ.md)、[故障排查](../TROUBLESHOOTING.md)和[运维手册](../OPERATIONS.md)（英文）。
- 官方[安装指南](https://docs.genlayer.com/validators/setup-guide)。
- 本指南的术语与 GenLayer [研究指南](https://genlayerlabs.github.io/research/)保持一致，详见 [GLOSSARY.md](GLOSSARY.md)。

如果发现某个步骤有误或已经过时，欢迎提交 issue 或 pull request，详见 [README.md](README.md)。
