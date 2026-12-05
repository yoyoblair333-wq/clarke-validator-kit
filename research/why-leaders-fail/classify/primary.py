"""Primary classifier (frozen before sampling; see PREREG.md). Standard library only.

Input: one reduced record (see scripts/sample.py, `reduce_tx`). Output: (fine_class, group, detail).
Rules are applied in the order written; the first rule that matches decides. Every rule names the Studio or
GenVM source it relies on (genlayer-studio v0.123.6 41c7366; genvm abb71bf, runners/genlayer-py-std/src).
"""
import base64
import re

GROUPS = {
    "NO_ERROR": "NO_ERROR",
    "NOT_EXECUTED": "NOT_EXECUTED",
    "DELIBERATE_REVERT": "INTENDED",
    "CALL_ARGS_MISMATCH": "CALLER",
    "CALL_NOT_ALLOWED": "CALLER",
    "CALLDATA_UNDECODABLE": "CALLER",
    "CONTRACT_SHAPE": "CONTRACT",
    "CONTRACT_SYNTAX": "CONTRACT",
    "INVALID_PACKAGE": "CONTRACT",
    "STORAGE_TYPE": "CONTRACT",
    "RETURN_NOT_ENCODABLE": "CONTRACT",
    "NONDET_RULE": "CONTRACT",
    "UNSUPPORTED_ENV": "CONTRACT",
    "MODEL_OUTPUT_PARSE": "CONTRACT",
    "EMPTY_PROMPT": "CONTRACT",
    "WEB_TLD_FORBIDDEN": "CONTRACT",
    "HOST_REFUSED": "CONTRACT",
    "EVM_REVERT": "CONTRACT",
    "RESOURCE_LIMIT": "CONTRACT",
    "VM_TRAP": "CONTRACT",
    "UNCAUGHT_EXCEPTION": "CONTRACT",
    "FEE_REFUSED": "SENDER_FEES",
    "WEB_FETCH_FAILED": "EXTERNAL",
    "LLM_PROVIDER_FAILED": "EXTERNAL",
    "INTERNAL": "EXTERNAL",
    "TIMEOUT": "TIMEOUT",
    "UNCLASSIFIABLE": "UNCLASSIFIABLE",
}
BUILDER_GROUPS = ("CALLER", "CONTRACT", "SENDER_FEES")
INFRA_GROUPS = ("EXTERNAL", "TIMEOUT")

# backend/protocol_rpc/fees.py:146-290 (33 FeeValidationError classes) and :6338 (budget codes)
FEE_CODES = frozenset("""FeeValidationError ArithmeticOverflow InvalidNumOfValidators InvalidAppealRounds InsufficientFees
BudgetTooLow MaxPriceExceeded FeeValueMustBeNonZero PhaseTimeoutOutOfBounds MessageAllocationsNotEqualBudget
AllocationTreeMalformed AllocationLifecycleBudgetInsufficient AllocationTreeBudgetInconsistent AllocationSubtreeMismatch
AllocationDuplicateKey AllocationTreeTooDeep ExternalAllocationInvalid InvalidFeeParams InvalidContractDescendantGrant
InvalidAppealBond TopUpCannotExtendSchedule MessageDeclaredBudgetInsufficient MessageFeesReportMismatch
MessageBudgetExceeded MessageAllocationsRestricted ContributionSegmentsFull MessageNoMatchingAllocation
MessageEmissionPhaseMismatch MessageFeeParamsMismatch TooManyMessages EqOutputsTooLarge SubmittedMessagesTooLarge
MessageEffectDescriptorMismatch ExecutionBudgetExceeded""".split())

# backend/node/genvm/error_codes.py:69-87 -> fine class, used only when nothing more specific is known
STUDIO_CODE_CLASS = {
    "LLM_RATE_LIMITED": "LLM_PROVIDER_FAILED", "LLM_NO_PROVIDER": "LLM_PROVIDER_FAILED",
    "LLM_PROVIDER_ERROR": "LLM_PROVIDER_FAILED", "LLM_INVALID_API_KEY": "LLM_PROVIDER_FAILED",
    "LLM_TIMEOUT": "LLM_PROVIDER_FAILED", "LLM_INVALID_PROMPT": "EMPTY_PROMPT",
    "WEB_REQUEST_FAILED": "WEB_FETCH_FAILED", "WEB_TLD_FORBIDDEN": "WEB_TLD_FORBIDDEN",
    "GENVM_TIMEOUT": "TIMEOUT", "CONTRACT_ERROR": "UNCAUGHT_EXCEPTION", "INTERNAL_ERROR": "INTERNAL",
}

# Lua causes (error_codes.py:91-97) as they appear inside a NondetException message
WEB_CAUSES = ("WEBPAGE_LOAD_FAILED",)
LLM_CAUSES = ("NO_PROVIDER_FOR_PROMPT", "STATUS_NOT_OK", "EMPTY_PROMPT")

EXC_LINE = re.compile(r"^([A-Za-z_][\w.]*)(?::\s?(.*))?$")
ARG_MISMATCH = re.compile(
    r"(missing \d+ required (positional|keyword-only) arguments?|takes (from \d+ to )?\d+ positional arguments? but \d+"
    r"|got an unexpected keyword argument|got multiple values for argument|takes no arguments)")
NOT_ALLOWED = ("call to private method", "called non-payable method", "method is abstract",
               "calls to methods that start with __ is forbidden", "unknown special method")
SHAPE = ("__init__ must be private", "improper contract: define __init__", "no contract defined",
         "only one contract is allowed", "__init__ is absent", "__init__ is not a function",
         "public method names should not start with")
ENV_EXC = ("ModuleNotFoundError", "ImportError", "FileNotFoundError", "PermissionError", "OSError",
           "BlockingIOError", "ConnectionError", "NotImplementedError")


def kind_and_message(rec):
    """Studio stores the leader result as bytes([ResultCode]) + utf-8 message (backend/node/genvm/base.py:131-135)."""
    raw = rec.get("leader", {}).get("result_b64")
    if not raw:
        return None, ""
    try:
        b = base64.b64decode(raw)
    except Exception:
        return None, ""
    if not b:
        return None, ""
    return b[0], b[1:].decode("utf-8", "replace")


def last_exception(stderr):
    """Exception line of the last traceback that is not an 'Exception ignored in' block, plus its notes."""
    if not stderr:
        return None, None, []
    lines = stderr.replace("\r", "").split("\n")
    starts = [i for i, l in enumerate(lines) if l.startswith("Traceback (most recent call last):")]
    starts = [i for i in starts if not (i > 0 and lines[i - 1].startswith("Exception ignored in"))]
    if not starts:
        return None, None, []
    i = starts[-1] + 1
    while i < len(lines) and (lines[i].startswith(" ") or lines[i].startswith("\t") or lines[i] == ""):
        i += 1
    if i >= len(lines):
        return None, None, []
    m = EXC_LINE.match(lines[i])
    if not m or lines[i].startswith("Traceback"):
        return None, None, []
    notes = []
    j = i + 1
    while j < len(lines) and lines[j] and not lines[j].startswith(("Traceback", "Exception ignored", "<sys>")):
        notes.append(lines[j])
        j += 1
    return m.group(1), (m.group(2) or ""), notes


def classify_exception(exc, msg, notes, stderr):
    short = exc.rsplit(".", 1)[-1]
    text = msg or ""
    if short == "NondetException":
        if any(c in text for c in WEB_CAUSES):
            return "WEB_FETCH_FAILED", "NondetException " + text[:60]
        if "TLD_FORBIDDEN" in text:
            return "WEB_TLD_FORBIDDEN", "NondetException " + text[:60]
        if "EMPTY_PROMPT" in text:
            return "EMPTY_PROMPT", "NondetException " + text[:60]
        if any(c in text for c in LLM_CAUSES):
            return "LLM_PROVIDER_FAILED", "NondetException " + text[:60]
        return "UNCLASSIFIABLE", "NondetException " + text[:60]
    if short == "SystemError":
        if re.match(r"\s*6\s*:\s*forbidden", text):
            return "NONDET_RULE", "SystemError 6 forbidden"
        return "HOST_REFUSED", "SystemError " + text[:40]
    if short == "JSONDecodeError":
        return "MODEL_OUTPUT_PARSE", short
    if short in ("SyntaxError", "IndentationError", "TabError"):
        return "CONTRACT_SYNTAX", short
    if short == "DecodingError" or text.startswith("invalid calldata"):
        return "CALLDATA_UNDECODABLE", short
    if any(s in text for s in NOT_ALLOWED):
        return "CALL_NOT_ALLOWED", short
    if any(s in text for s in SHAPE):
        return "CONTRACT_SHAPE", short
    if short == "TypeError" and ARG_MISMATCH.search(text):
        return "CALL_ARGS_MISMATCH", short
    if "Prompt cannot be empty" in text:
        return "EMPTY_PROMPT", short
    if any(n.strip() == "key 'Return'" for n in notes):  # calldata.encode note on the return value
        return "RETURN_NOT_ENCODABLE", short
    if any(n.startswith("during processing type") or n.startswith("during generating field") for n in notes):
        return "STORAGE_TYPE", short
    if short in ENV_EXC or (short == "RuntimeError" and "can't start new thread" in text):
        return "UNSUPPORTED_ENV", short
    return "UNCAUGHT_EXCEPTION", short


def classify_vm_message(m, rec, stderr):
    """VM error strings: backend/node/genvm/origin/public_abi.py:53-389."""
    code = (rec.get("leader", {}).get("error_code") or "")
    if m.startswith("exit_code"):
        exc, msg, notes = last_exception(stderr)
        if exc is None:
            return "UNCLASSIFIABLE", "exit_code without traceback"
        return classify_exception(exc, msg, notes, stderr)
    if m == "timeout":
        return "TIMEOUT", "timeout/" + (code or "none")
    if m == "forbidden":
        return "NONDET_RULE", "vm forbidden"
    if m.startswith("invalid_contract"):
        return "INVALID_PACKAGE", m[:60]
    if m.startswith("malformed_entry"):
        return "CALLDATA_UNDECODABLE", m
    if m.startswith("out_of message_fee") or m.startswith("fee "):
        return "FEE_REFUSED", m[:60]
    if m.startswith("out_of") or m == "OOM" or m == "wasm_trap out_of_fuel":
        return "RESOURCE_LIMIT", m[:60]
    if m.startswith("wasm_trap"):
        return "VM_TRAP", m[:60]
    if m.startswith("leader_fault"):
        return "INTERNAL", m[:60]
    if m.startswith("evm reverted"):
        return "EVM_REVERT", m
    if code in STUDIO_CODE_CLASS:
        return STUDIO_CODE_CLASS[code], "studio code " + code
    return "UNCLASSIFIABLE", "vm message " + m[:60]


def classify(rec):
    lead = rec.get("leader")
    if not lead or not lead.get("execution_result"):
        return "NOT_EXECUTED", GROUPS["NOT_EXECUTED"], "no leader receipt"
    if lead["execution_result"] == "SUCCESS":
        return "NO_ERROR", "NO_ERROR", ""
    code = lead.get("error_code") or ""
    raw = lead.get("raw_error") or {}
    ctx = raw.get("ctx") if isinstance(raw, dict) else None
    # R3 Studio fee accounting (backend/node/base.py:1164-1172)
    if code in FEE_CODES or (isinstance(ctx, dict) and ctx.get("source") == "studio_fee_accounting"):
        return "FEE_REFUSED", "FEE_REFUSED", "studio " + (code or "fee")
    kind, msg = kind_and_message(rec)
    stderr = lead.get("stderr") or ""
    if kind == 1:  # USER_ERROR (host_fns.py:24)
        if msg.startswith("vm error: "):
            # a nondet sub-VM failed and genlayer.vm.unpack_result re-raised it (genlayer/vm/__init__.py:146-148)
            fine, det = classify_vm_message(msg[len("vm error: "):], rec, stderr)
            return fine, GROUPS[fine], "in nondet block: " + det
        return "DELIBERATE_REVERT", "INTENDED", "UserError"
    if kind == 2:  # VM_ERROR
        fine, det = classify_vm_message(msg, rec, stderr)
        return fine, GROUPS[fine], det
    if kind in (3, 4):
        return "INTERNAL", "EXTERNAL", f"result kind {kind}"
    if code in STUDIO_CODE_CLASS:
        fine = STUDIO_CODE_CLASS[code]
        return fine, GROUPS[fine], "studio code only " + code
    return "UNCLASSIFIABLE", "UNCLASSIFIABLE", "no result bytes"
