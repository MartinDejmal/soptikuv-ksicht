"""Fail closed on an unreviewed voice policy; OpenClaw enforces the allowlist.

Profile 'full' removes profile narrowing, NOT the agent's finite allow filter.
OpenClaw 2026.11.3 intersects the agent filter with all other policy layers;
the explicit finite allowlist also disables Codex native capabilities and MCP.
The plugin's execution guard is an additional boundary, not a replacement.
"""
from pathlib import Path
from .contract import TOOLS, PLUGIN


class PolicyError(Exception): pass


def check_config(config, workspace):
    agent = config.get("agents", {}).get("entries", {}).get("ksicht")
    if not isinstance(agent, dict): raise PolicyError("agent_unavailable")
    if Path(agent.get("workspace", "")).resolve() != Path(workspace).resolve():
        raise PolicyError("unsafe_agent_workspace")
    policy = agent.get("tools")
    if (not isinstance(policy, dict) or set(policy) != {"profile", "allow", "deny"}
            or policy["profile"] != "full" or policy["deny"] != []
            or not isinstance(policy["allow"], list) or len(policy["allow"]) != len(TOOLS)
            or not all(isinstance(tool, str) for tool in policy["allow"])
            or set(policy["allow"]) != set(TOOLS)):
        raise PolicyError("unsafe_agent_policy")
    if agent.get("subagents") or agent.get("agentDir"):
        raise PolicyError("unsafe_agent_policy")
    plugins = config.get("plugins", {})
    entry = plugins.get("entries", {}).get(PLUGIN, {})
    if entry.get("enabled") is not True or ("allow" in plugins and PLUGIN not in plugins["allow"]):
        raise PolicyError("limited_tools_plugin_unavailable")
    if Path(entry.get("config", {}).get("workspace", "")).resolve() != Path(workspace).resolve():
        raise PolicyError("unsafe_plugin_workspace")
    codex = plugins.get("entries", {}).get("codex", {})
    # This deployment was qualified with the default local Codex harness. A
    # changed transport/native config requires a fresh audit, not an implicit grant.
    if codex.get("enabled") is False or codex.get("config", {}) != {}:
        raise PolicyError("unreviewed_codex_configuration")
    if config.get("tools", {}).get("web", {}).get("search", {}).get("provider") != "codex":
        raise PolicyError("unreviewed_search_provider")
    return agent


def check_runtime_report(report, workspace, session_key):
    if not isinstance(report, dict): raise PolicyError("missing_runtime_tool_report")
    if (report.get("sessionKey") != session_key or not isinstance(report.get("workspaceDir"), str)
            or Path(report["workspaceDir"]).resolve() != Path(workspace).resolve()):
        raise PolicyError("unsafe_runtime_identity")
    if not isinstance(report.get("tools"), dict): raise PolicyError("unexpected_runtime_tools")
    entries = report["tools"].get("entries", [])
    if (not isinstance(entries, list) or len(entries) != len(TOOLS)
            or not all(isinstance(item, dict) and isinstance(item.get("name"), str) for item in entries)
            or {item.get("name") for item in entries if isinstance(item, dict)} != set(TOOLS)
            or any(not isinstance(e.get("schemaChars"), int) or e["schemaChars"] <= 0 for e in entries)):
        raise PolicyError("unexpected_runtime_tools")
