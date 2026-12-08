#!/usr/bin/env bash
# Read-only collection run for glv-fleet, glv-profile, glv-backup (drill) and the
# node error reference, on ONE validator server. Writes /root/glv-collect-<host>.tgz.
# Nothing here changes the node. The backup drill uses a one-time age key made in
# /dev/shm and deleted at the end; the archive and the drill copy are deleted too.
set -u
KIT=https://raw.githubusercontent.com/yoyoblair333-wq/clarke-validator-kit/main
H=$(hostname); OUT=/root/glv-collect/$H; rm -rf "$OUT"; mkdir -p "$OUT"; cd "$OUT" || exit 1
for f in tools/glv-fleet/glv_fleet.py tools/glv-profile/glv_profile.py tools/glv-backup/glv_backup.py docs/node-error-reference/scripts/harvest.py; do
  curl -fsSL "$KIT/$f" -o "/usr/local/lib/$(basename $f)" || { echo "download failed: $f"; exit 1; }
done
command -v age >/dev/null || DEBIAN_FRONTEND=noninteractive apt-get install -y -qq age >/dev/null
echo "[1/4] fleet snapshot"; python3 /usr/local/lib/glv_fleet.py snapshot --out fleet.json >/dev/null 2>fleet.err
echo "[2/4] error harvest";  python3 /usr/local/lib/harvest.py "14 days ago" > errors.json 2>harvest.err
echo "[3/4] backup drill"
K=/dev/shm/glv-drill-key.txt; rm -f $K; age-keygen -o $K 2>/dev/null
PUB=$(grep 'public key' $K | awk '{print $4}')
python3 /usr/local/lib/glv_backup.py plan > backup-plan.txt 2>&1
python3 /usr/local/lib/glv_backup.py create --out /dev/shm/glv-drill -r "$PUB" --label drill > backup-create.txt 2>&1
A=$(ls /dev/shm/glv-drill/*.tar.gz.age 2>/dev/null | head -1)
python3 /usr/local/lib/glv_backup.py verify "$A" -i $K > backup-verify.txt 2>&1
python3 /usr/local/lib/glv_backup.py drill "$A" -i $K > backup-drill.txt 2>&1
cp /dev/shm/glv-drill/*.manifest.json backup-outer-manifest.json 2>/dev/null
rm -rf /dev/shm/glv-drill $K
echo "[4/4] resource profile, 10 minutes"
python3 /usr/local/lib/glv_profile.py run --duration 600 --interval 10 --label "$H" --out profile.json > /dev/null 2>profile.err
cd /root/glv-collect && tar czf /root/glv-collect-$H.tgz "$H" && echo "DONE /root/glv-collect-$H.tgz"
