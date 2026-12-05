# Clarke doğrulayıcısı için hızlı başlangıç

Bu rehber, sıfırdan kurulmuş bir Ubuntu sunucusunu çalışan bir GenLayer Clarke doğrulayıcısına dönüştürür. [docs.genlayer.com](https://docs.genlayer.com/validators/setup-guide) adresindeki resmi kurulum rehberini ve bu kitin kurulum betiği [`install.sh`](../../install.sh) dosyasını temel alır. Aşağıdaki her komut bu kaynaklarla karşılaştırılarak doğrulanmış ve hiç değiştirilmeden aktarılmıştır.

Kapsanan sürümler: düğüm `v0.6.1`, GenLayer CLI `0.40.1` veya üstü, `4221` zincirindeki Clarke.

## 1. Başlamadan önce

Bir sunucuya ve kendi bilgisayarında birkaç hazırlığa ihtiyacın var.

| Kaynak | Gereksinim |
|---|---|
| Bellek | 16 GB RAM |
| CPU | 8 çekirdek, yalnızca AMD64 |
| Disk | 128 GB SSD veya NVMe |
| İşletim sistemi | 64 bit Linux (kit, Ubuntu 22.04 ve 24.04 için hazırlandı) |
| Yazılım | Docker, Python 3.10 veya üstü |

Resmi rehber 128 GB swap öneriyor. `install.sh` 16 GB oluşturur; diskin yetiyorsa daha fazlasını ekle. Ayrıntılar [sistem gereksinimleri](https://docs.genlayer.com/validators/system-requirements) sayfasında.

Bir doğrulayıcı üç adres kullanır:

| Adres | Nedir | Nerede durur |
|---|---|---|
| Sahip (owner) | Stake'i yönetir: katılma, yatırma, çıkış, kimlik bilgileri | Kendi bilgisayarında, asla sunucuda değil |
| Operatör (operator) | Konsensüs görevlerini imzalar | Sunucudaki düğümün keystore'unda |
| Doğrulayıcı cüzdanı (validator wallet) | Katıldığında oluşturulan bir sözleşme; zincir üstündeki kimliğin | Anahtarı yoktur; sahip yönetir |

GenLayer CLI'ı kendi bilgisayarına kur:

```bash
npm install -g genlayer@latest
genlayer --version
```

CLI cüzdanlarının kurtarma ifadesi (seed phrase) yoktur. Bir cüzdanı geri getirmenin tek yolu keystore dosyası ile parolasıdır; ikisini de sunucu dışında bir yere yedekle.

## 2. Doğrulayıcıyı kaydet

Kendi bilgisayarında `genlayer account create` ile bir sahip hesabı ve bir operatör hesabı oluştur. Ardından Clarke'taki güncel stake değerlerine bak:

```bash
genlayer staking epoch-info --network testnet-clarke
```

Oluşturduğun operatörle katıl. Operatörün yerel CLI'ındaki bir hesap olması gerekir, çünkü CLI onunla bir sahiplik kanıtı (proof of possession) imzalar; yalnızca adres vermek yetmez.

```bash
genlayer staking validator-join --amount 50gen --operator <OPERATOR_ADDRESS> \
  --account owner --network testnet-clarke
```

`50gen` yerine yatıracağın miktarı yaz. Clarke 0. epoch'tayken alt sınır uygulanmaz, bu yüzden daha küçük bir katılım da kabul edilir; ama doğrulayıcı ancak öz stake'i alt sınıra (varsayılan 42.000 GEN) ulaştığında seçilmeye başlar. Stake etmeden önce [Epoch Zero](https://docs.genlayer.com/validators/epoch-zero) sayfasını oku.

Komutun yazdırdığı doğrulayıcı cüzdanı adresini not al ve kontrol et:

```bash
genlayer staking validator-info <VALIDATOR_WALLET> --network testnet-clarke
```

## 3. API anahtarlarını edin

- **Zincir RPC anahtarı.** Düğümün zincire açtığı WebSocket bağlantısı için kendi anahtarın gerekir. [app.conduit.xyz/rpc-keys](https://app.conduit.xyz/rpc-keys) adresinden oluştur. Anahtar ortam değişkeni olarak `GENLAYERNODE_ROLLUP_GENLAYERCHAINRPCKEY` içine girer; asla URL'lere ya da `config.yaml` dosyasına yazılmaz.
- **LLM anahtarı.** GenVM en az bir LLM sağlayıcısına ihtiyaç duyar. Kitin yardımcı betiği bir OpenRouter anahtarını `OPENROUTERKEY` olarak kaydeder. Diğer sağlayıcılar için [GenVM yapılandırması](https://docs.genlayer.com/validators/genvm-configuration) sayfasına bak.

## 4. Düğümü kur

Sunucuda, root olarak:

```bash
git clone https://github.com/yoyoblair333-wq/clarke-validator-kit.git
cd clarke-validator-kit
sudo bash install.sh <VALIDATOR_WALLET_ADDRESS> <OPERATOR_ADDRESS>
```

`install.sh` şunları yapar:

- Docker, `python3-yaml` ve `patchelf` kurar; swap ve yalnızca SSH'a izin veren bir güvenlik duvarı ekler;
- `v0.6.1` düğümünü `/opt/genlayer/v0.6.1` dizinine indirir, SHA-256 sağlama toplamını kontrol eder ve `/opt/genlayer/current` bağlantısını ona yönlendirir;
- GenVM kurulumunu `current` bağlantısı üzerinden değil, sürümün gerçek dizininden çalıştırır;
- Clarke değerleriyle `configs/node/config.yaml` dosyasını yazar ve Clarke protokol manifestini indirir;
- WebDriver konteynerini başlatır ve `genlayer-node` systemd servisini kurar.

Kit SHA-256 sağlama toplamını kontrol eder, ancak sağlama toplamı dosyasının imzasını kontrol etmez. İmzayı da doğrulamak istersen [cosign](https://docs.sigstore.dev/cosign/system_config/installation/) kur ve şunu çalıştır:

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

## 5. Clarke yapılandırmasını kontrol et

`install.sh` bu değerleri yazar. Düğümü elle kuruyorsan, onu bir Clarke düğümü yapan satırlar bunlardır:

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

- Clarke, `4221` zincirini ve RPC adreslerini Bradbury ile paylaşır. Clarke'ı seçen yalnızca `consensus.consensusaddress` ve manifesttir.
- `v0.6.1` düğümü Clarke'ı adresten tanıyamaz; bu yüzden `node.network` değerini `clarke` yap. Bunu mevcut `node:` bölümüne ekle; bölümün tamamını değiştirme, çünkü orada `node.mode`, `node.validatorWalletAddress` ve `node.operatorAddress` de bulunur.
- Manifest `configs/node/protocol-manifest.json` konumunda olmalıdır. Elle indirmek için düğüm dizininde şunu çalıştır:

```sh
mkdir -p configs/node
curl -fsSL https://docs.genlayer.com/validators/clarke.protocol-manifest.json -o configs/node/protocol-manifest.json
```

## 6. Gizli bilgileri ekle ve operatör anahtarını içe aktar

Bunları sırayla çalıştır. Her istem yazdığını gizler ve her değer `/opt/genlayer/node.env` dosyasına (izin 600) kaydedilir:

```bash
bash /root/setkey.sh        # Conduit RPC key
bash /root/setllm.sh        # OpenRouter (or other LLM) key
bash /root/setnodepass.sh   # node keystore password
bash /root/import-operator.sh /root/.genlayer/keystores/operator.json
```

`import-operator.sh`, CLI ile oluşturduğun operatör keystore'unu düğüm cüzdanına aktarır. Senden, bu keystore için CLI'da belirlediğin parolayı ister. Sunucuya yalnızca operatör keystore'unu kopyala; sahip anahtarı oraya asla gitmez.

Resmi rehber ikinci bir yol da anlatır: şifreli keystore dosyasını doğrudan kurmak. Böylece dışa aktarma parolası süreç argümanlarında görünmez. Bkz. [Import the Operator Key](https://docs.genlayer.com/validators/setup-guide#import-the-operator-key).

## 7. İlk başlatmadan önce doctor çalıştır

`doctor`, kurulum dizininden ve düğümün kullanacağı ortamın aynısıyla çalıştırılmalıdır:

```bash
cd /opt/genlayer/current
set -a; . /opt/genlayer/node.env; set +a
./bin/genlayernode doctor
```

Sırasıyla şunları denetler: zincir bağlantısı; konsensüs dağıtımının `consensus.manifestpath` konumundaki protokol manifestiyle uyumu; ve GenVM (ikili dosyalar, modül yapılandırması, her LLM sağlayıcısına canlı bir çağrı ve WebDriver). `v0.6.0` sürümünden beri doğrulayıcı katılımını ve operatör anahtarının kilidinin açılabildiğini de kontrol eder.

İşe yarar seçenekler:

- `doctor --only config` yapılandırma dosyalarını ağa çıkmadan kontrol eder.
- `genlayernode doctor fix` tüm onarımları tek seferde çalıştırır.
- `doctor --output json` her bulgu için bir `code` ve bir `action` içeren tek bir JSON belgesi üretir.
- `v0.6.1`, takılan senkronizasyon ve geciken olay iletimi için `NODE_SYNC_STUCK` ve `NODE_EVENTS_STALLED` gibi yeni kodlar ekler.

doctor temiz geçmeden düğümü başlatma.

## 8. Düğümü başlat ve izle

```bash
systemctl start genlayer-node && journalctl -u genlayer-node -f
```

Servis açılışta başlar ve çökerse yeniden başlar. Daha sonra durumunu kontrol etmek için:

```bash
systemctl status genlayer-node
journalctl -u genlayer-node -n 50 --no-pager
cat /root/.gl-monitor.state
genlayer staking validator-info <VALIDATOR_WALLET_ADDRESS> --network testnet-clarke
```

Telefon bildirimleri isteğe bağlıdır. [ntfy](https://ntfy.sh) uygulamasını kur, uzun ve rastgele adlı bir konuya abone ol, sonra şunu çalıştır:

```bash
echo your-random-topic-name > /root/.ntfy_topic
```

## 9. v0.6.1'de sağlık kontrolü ve uyarılar

`v0.6.0` kullanıyorsan `v0.6.1` sürümüne yükselt. `v0.6.0` sürümünde bir sağlayıcı kesintisi ya da dolan disk `/health` uç noktasının 503 döndürmesine yol açar; bu koda göre çalışan bir yeniden başlatma döngüsü de görevlerin kaçırılmasına ve hareketsizlik ihlali (idleness strike) almaya neden olabilir.

`v0.6.1` sürümünde:

- `/health` yalnızca senkronizasyon döngüsü takıldığında, olay yönlendiricisi takıldığında ya da zincire giden iki bağlantı birden koptuğunda 503 döndürür;
- sağlayıcı kesintisi, dolan disk ya da başarısız gönderim kaydı HTTP 200 ile `degraded` olarak raporlanır;
- diskin dolmasına 72 saatten az kaldığında `disk_filling_up` uyarısı görünür.

Uyarı kuralların ya da yeniden başlatma politikan 503 koduna bakıyorsa onları gözden geçir. Kitin izleme betiği `/health` uç noktasına değil, systemd servisine ve günlük etkinliğine bakar; bu yüzden etkilenmez. `9153` operasyon portu Prometheus metriklerini de sunar:

```sh
curl -s http://localhost:9153/metrics | grep genlayer_node_
```

Ayrıntılar için [değişiklik günlüğü](https://docs.genlayer.com/validators/changelog) ve [izleme](https://docs.genlayer.com/validators/monitoring) sayfalarına bak.

## 10. En sık 10 sorun ve çözümü

### 10.1 Düğüm hemen kapanıyor: `genvm interpreter path is stale`

GenVM kurulumu `current` bağlantısı üzerinden ya da dosyalar son yerlerine taşınmadan önce çalıştırılmış. Kurulumu sürümün gerçek dizininden yeniden çalıştır:

```bash
cd /opt/genlayer/v0.6.1
python3 /opt/genlayer/v0.6.1/opt/genvm/current/bin/setup.py
systemctl restart genlayer-node
```

### 10.2 GenVM kurulumu başarısız: `patchelf is not on PATH`

Ubuntu bulut imajlarında `patchelf` gelmez. `apt-get install -y patchelf` komutunu çalıştır, sonra kurulumu 10.1'deki gibi tekrarla.

### 10.3 `GenVM internal error` ya da `WEBDRIVER_UNAVAILABLE`

`genlayer-node-webdriver` konteynerindeki arayüzsüz (headless) tarayıcı takılmış. Sağlık kontrolü başarısız oluyor, ama Docker bir konteyneri yalnızca kapandığında yeniden başlatır. Elle yeniden başlat:

```bash
docker restart genlayer-node-webdriver
```

Kitin watchdog betiği bunu 5 dakikada bir kontrol eder ve gerekirse kendisi yeniden başlatır.

### 10.4 Zincir RPC'sinden `401 Unauthorized`

Düğümün WebSocket bağlantısı kendi Conduit anahtarını ister. CLI ise HTTP üzerinden anahtarsız çalışır; kafa karıştıran da budur. `rollup.provider` değerinin `conduit` olduğunu kontrol et, `bash /root/setkey.sh` çalıştır ve düğümü yeniden başlat.

### 10.5 Sözleşmeler başarısız oluyor, hiçbir LLM yanıt vermiyor

GenVM'in çalışan en az bir LLM sağlayıcı anahtarına ihtiyacı var. `bash /root/setllm.sh` çalıştır, düğümü yeniden başlat ve doctor'ı tekrar çalıştır: her sağlayıcıyı tek tek çağırır.

### 10.6 Yükleme sahip cüzdanına geldi ama stake değişmedi

Sahip cüzdanındaki fonlar sadece bakiyedir. Onları doğrulayıcıya yatır ve ücretler için sahip cüzdanında 10 GEN kadar bırak:

```bash
genlayer staking validator-deposit <VALIDATOR_WALLET> --amount 42000gen \
  --account owner --network testnet-clarke
```

### 10.7 `validator-deposit` parola isteminde takılıyor

Bazı terminallerde istem hiçbir girdiyi kabul etmez. Parolayı yalnızca root'un okuyabildiği bir dosyadan oku; böylece ne ekranda ne de komut geçmişinde görünür:

```bash
genlayer staking validator-deposit <VALIDATOR_WALLET> --amount 42000gen \
  --account owner --network testnet-clarke --password "$(cat /root/owner-password.txt)"
```

### 10.8 Doğrulayıcı `active` değil, `joined` görünüyor

0. epoch boyunca stake'i ne olursa olsun hiçbir doğrulayıcı seçilmez. `validator-info` öz stake'in alt sınıra eşit ya da üstünde olduğunu ve yasak olmadığını gösteriyorsa her şey yolunda. Ağ 2. epoch'a geçmeden önce stake'ini alt sınıra tamamla; yoksa doğrulayıcının aktif ağırlığı olmaz. Bkz. [Epoch Zero](https://docs.genlayer.com/validators/epoch-zero).

### 10.9 SSH `REMOTE HOST IDENTIFICATION HAS CHANGED` diyor

Sunucuyu yeniden kurduktan sonra bu beklenen bir durumdur. Eski parmak izini sil ve yeniden bağlan:

```bash
ssh-keygen -R <SERVER_IP>
```

### 10.10 Aynı operatör anahtarıyla asla iki düğüm çalıştırma

Aynı operatör anahtarıyla imza atan iki düğüm, çift imza demektir. Operatörü yeni bir sunucuya taşımadan önce eski düğümü durdur. Kitin [yük devretme tasarımı](../../failover/README.md), yedek düğüm devralmadan önce ana düğümü durdurur.

## 11. Daha fazla yardım

- Bu kitteki [Clarke Doğrulayıcı SSS](../FAQ.md), [sorun giderme](../TROUBLESHOOTING.md) ve [operasyon el kitabı](../OPERATIONS.md) (İngilizce).
- Resmi [kurulum rehberi](https://docs.genlayer.com/validators/setup-guide).
- Bu rehberdeki terimler GenLayer'ın [araştırma rehberini](https://genlayerlabs.github.io/research/) izler; bkz. [GLOSSARY.md](GLOSSARY.md).

Bir adım yanlış ya da güncelliğini yitirmişse bir issue ya da pull request aç; bkz. [README.md](README.md).
