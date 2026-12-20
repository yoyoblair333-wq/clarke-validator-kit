#!/usr/bin/env python3 -I
"""verify.py: independent greps over the vendored inputs, plus a planted-tree control."""
import json, os, re, subprocess, sys, tempfile
H=os.path.dirname(os.path.abspath(__file__)); I=H+"/inputs/"
r=json.load(open(H+"/results.json")); ok=0
def check(c,m):
    global ok
    print(("PASS " if c else "FAIL ")+m); ok+=bool(c)
    if not c: sys.exit(1)
js=open(I+"genlayer-js-2.2.1-index.d.ts").read(); pc=open(I+"genlayer-py-0.19.2-genlayer_client.py").read(); pv=open(I+"genlayer-py-0.19.2-vesting_actions.py").read()
py=pc+pv
check((r["js_client"],r["js_staking"],r["js_vesting"])==(45,30,59),"JS counts 45 client / 30 staking / 59 vesting")
check((r["py_client_class"],r["py_vesting_module_functions"])==(58,23),"Py counts 58 class methods / 23 vesting module functions")
check(r["js_with_py_match"]==73 and len(r["only_js"])==61 and len(r["only_py"])==8,"73 matched, 61 JS-only, 8 Py-only by name")
for n,pat in [("getQuarantinedValidators","quarantin"),("cancelTransaction","cancel_transaction"),("getContractCode","get_contract_code"),("finalizeTransaction","finalize_transaction"),("getEpochInfo","epoch_info")]:
    check(n in js and pat not in py.lower(),f"{n} is in the JS types and {pat} is absent from the Py files")
for n in ["wait_for_decision","wait_for_finalization","get_appeal_quote","get_transaction_lifecycle","fund_account"]:
    check("def "+n in pc,f"Py client class defines {n}")
check(r["py_vesting_on_client_class"]==[] and not re.search(r"def vested_amount",pc),"no vesting method is defined on the Py client class")
check(len(re.findall(r"^\s{4}vesting\w*:",js,re.M))>=40 or "vestingName" in js,"JS vesting accessors present in the JS types")
d=tempfile.mkdtemp(); open(d+"/a.d.ts","w").write("interface StakingActions {\n    foo: () => void;\n    barBaz: () => void;\n}\ninterface VestingActions {\n    vestingX: () => void;\n}\ntype GenLayerClient<T> = {\n    readContract: () => void;\n    onlyJs: () => void;\n} & StakingActions & VestingActions;\n")
open(d+"/c.py","w").write("class GenLayerClient:\n    def read_contract(self): pass\n    def foo(self): pass\n    def only_py(self): pass\n")
open(d+"/v.py","w").write("def vesting_x(self): pass\n")
subprocess.run([sys.executable,"-I",H+"/parity.py",d+"/a.d.ts",d+"/c.py",d+"/v.py",d+"/o.json"],check=True,capture_output=True)
o=json.load(open(d+"/o.json"))
check(o["only_js"]==["barBaz","onlyJs"] and o["only_py"]==["only_py"] and o["js_with_py_match"]==3,"planted tree: finds barBaz and onlyJs as JS-only, only_py as Py-only")
print(ok,"checks passed")
