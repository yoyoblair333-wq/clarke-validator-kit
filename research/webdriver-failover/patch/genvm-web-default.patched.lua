local lib = require("lib-genvm")
local web = require("lib-web")

local function status_is_good(status)
	return status >= 200 and status < 300 or status == 304
end

-- With more than one sidecar, a render's time is split: the first sidecar gets
-- FIRST_S of the TOTAL_S budget and a retry gets what is left, so a sidecar that
-- hangs (frozen, or alive but too slow) costs part of the budget instead of the
-- render. TOTAL_S is the module's HTTP client timeout
-- (implementation/src/common/mod.rs, `base_client_builder`), so the worst case
-- is unchanged. With one sidecar nothing is split and nothing changes.
-- `meta.webdriver_total_timeout_s` / `meta.webdriver_first_attempt_timeout_s`
-- in the web module config override the two numbers.
local DEFAULT_TOTAL_S = 300
local DEFAULT_FIRST_S = 150

local function render_budget()
	local total, first = DEFAULT_TOTAL_S, DEFAULT_FIRST_S
	local meta = web.rs.config.meta
	if type(meta) == "table" then
		total = tonumber(meta.webdriver_total_timeout_s) or total
		first = tonumber(meta.webdriver_first_attempt_timeout_s) or first
	end
	return total, math.min(first, total)
end

-- The sidecar was unreachable or answered with a 5xx, or (only when the budget
-- is split) it did not answer within its share. Anything else, such as a page
-- over the size limit or a rejected query, would fail the same way on another
-- one
local function is_retryable_sidecar_failure(err, retry_timeouts)
	if err == nil then
		return false
	end
	if err.ctx.timed_out then
		return retry_timeouts
	end
	for _, cause in ipairs(err.causes) do
		if cause == "SENDING_REQUEST" then
			return true
		end
		if cause == "STATUS_NOT_OK" then
			return (tonumber(err.ctx.status) or 0) >= 500
		end
	end
	return false
end

function Render(ctx, payload)
	---@cast payload WebRenderPayload
	web.check_url(payload.url)

	local url_params = "?url="
		.. lib.rs.url_encode(payload.url)
		.. "&mode="
		.. payload.mode
		.. "&waitAfterLoaded="
		.. tostring(payload.wait_after_loaded or 0)

	-- This hop goes to *our own* webdriver sidecar, never to the contract's URL,
	-- so the extent of this `pcall` is exactly the trust boundary: everything it
	-- can catch is this node's environment failing, and nothing it catches is an
	-- observation about the page.
	--
	-- The `pcall` does NOT soften the failure -- it labels it. A sidecar we
	-- cannot reach or that answers badly means we have no observation to report,
	-- so the error stays fatal and this validator abstains (Timeout) rather than
	-- voting on a result it never computed. Contrast `Request` below, whose URL
	-- is contract-controlled: a failure there IS an observation, so it is
	-- lowered to non-fatal. The page's own outcome likewise arrives as a `200`
	-- plus a `resulting-status` header and is handled further down, non-fatally.
	--
	-- A sidecar failure is retried once, on the next configured sidecar, so a
	-- single one being restarted costs no render.
	local function render_on(host, timeout)
		return pcall(lib.rs.request, ctx, {
			method = "GET",
			url = host .. "/render" .. url_params,
			headers = {},
			error_on_status = true,
			response_body_max_size = payload.size_limit,
			unfiltered = true,
			timeout = timeout,
		})
	end

	local hosts = web.rs.config.webdriver_host
	local first = math.floor(lib.rs.random_float() * #hosts) + 1
	local split = #hosts > 1
	local total_s, first_s = render_budget()
	local started_ms = lib.rs.monotonic_ms()
	local success, result = render_on(hosts[first], split and first_s or nil)

	local failure = not success and lib.rs.as_user_error(result) or nil
	if is_retryable_sidecar_failure(failure, split) then
		local next_host = hosts[first % #hosts + 1]
		local timeout = nil
		if split then
			local left_s = total_s - (lib.rs.monotonic_ms() - started_ms) / 1000
			timeout = math.max(left_s, 1)
		end
		lib.log {
			level = "warning",
			audience = "operator",
			message = "webdriver failed, retrying on the next one",
			host = hosts[first],
			next_host = next_host,
			error = failure,
			timeout_s = timeout,
		}
		success, result = render_on(next_host, timeout)
	end

	if not success then
		web.reraise_as_webdriver_unavailable(result)
	end

	lib.log {
		level = "debug",
		message = "web render result",
		result = result,
	}

	local status = tonumber(result.headers["resulting-status"])

	if not status_is_good(status) then
		lib.rs.user_error {
			causes = { "WEBPAGE_LOAD_FAILED" },
			fatal = false,
			ctx = {
				url = payload.url,
				status = status,
				body = result.body,
			},
		}
	end

	if payload.mode == "screenshot" then
		return {
			image = result.body,
		}
	else
		return {
			text = result.body,
		}
	end
end

function Request(ctx, payload)
	---@cast payload WebRequestPayload

	-- `check_url` returns true when the host is in `always_allow_hosts`; such
	-- hosts are sent through the unfiltered client. Everything else goes through
	-- the SSRF-guarded client, whose resolver drops non-globally-routable
	-- addresses. The hostname is kept in the URL either way (rewriting it to an
	-- IP would break TLS SNI / cert verification and is what broke HTTPS).
	local allowlisted = web.check_url(payload.url)

	local success, result = pcall(lib.rs.request, ctx, {
		method = payload.method,
		url = payload.url,
		headers = payload.headers,
		body = payload.body,
		sign = payload.sign,
		response_body_max_size = payload.size_limit,
		unfiltered = allowlisted,
	})

	if success then
		return result
	end

	lib.reraise_with_fatality(result, false)
end
