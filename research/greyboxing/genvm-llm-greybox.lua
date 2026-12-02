-- genvm-llm-greybox.lua - drop-in LLM-module script for a GenLayer validator.
--
-- Point `lua_script_path` in genvm-module-llm.yaml at this file and add the
-- config directory to `lua_path` (see README.md, "Deploying on a node").
--
-- 1. Run GenVM's stock script. It defines the global entry points
--    Setup / Teardown / ExecPrompt / ExecPromptTemplate and keeps all of its
--    budget, timeout, fallback and stats logic.
-- 2. Install the greybox layer on the shared lib-llm module table, which the
--    stock entry points call into.

require("genvm-llm-default")

local lib = require("lib-genvm")
local llm = require("lib-llm")
local greybox = require("greybox")

-- Node-operator settings. Keep these private: the point of greyboxing is that
-- an attacker cannot know exactly how each validator prompts its models.
local NODE_CONFIG = {
	rotate_providers = false, -- set true once 2+ providers have keys in node.env
}

greybox.new({
	filter_text = lib.rs.filter_text,
	filter_image = lib.rs.filter_image,
	random_float = lib.rs.random_float,
	log = lib.log,
	templates = llm.rs.templates,
}, NODE_CONFIG).install(llm)
