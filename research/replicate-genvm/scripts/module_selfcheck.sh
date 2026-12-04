#!/usr/bin/env bash
# Module start-up self-checks on the assembled release root ($1). No API keys are set.
R=$1
run() { local name=$1; shift; local out; out=$(env -u OPENAIKEY -u HEURISTKEY -u ANTHROPICKEY -u XAIKEY -u GEMINIKEY -u ATOMAKEY timeout 5 "$@" 2>&1); local rc=$?
  echo "### $name"; echo "cmd: ${*#$R/}"; echo "exit: $rc"; echo "$out" | grep -E '"level":"(warn|error)"|no valid backend|Error|error:' | cut -c1-300 | head -12; echo; }
run "S1 release smoke test (llm, --allow-empty-backends)" $R/bin/genvm-modules llm --allow-empty-backends --config $R/config/genvm-module-llm.yaml
run "S2 llm default config, no keys, no flag" $R/bin/genvm-modules llm --config $R/config/genvm-module-llm.yaml
run "S3 web default config" $R/bin/genvm-modules web --config $R/config/genvm-module-web.yaml
run "S4 llm, config path missing" $R/bin/genvm-modules llm --allow-empty-backends --config $R/config/does-not-exist.yaml
run "S5 manager default config" $R/bin/genvm-modules manager --port 3998
