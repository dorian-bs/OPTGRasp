---
type: setup
tool: superpowers
status: active
updated: 2026-04-02
tags: [superpowers, codex, skills]
---

# Superpowers Setup For Codex

Repository: https://github.com/obra/superpowers

## Installed State On This Machine

- Clone path: ~/.codex/superpowers
- Skills symlink: ~/.agents/skills/superpowers -> ~/.codex/superpowers/skills
- Codex config: ~/.codex/config.toml with multi_agent enabled

## Standard Install (Codex)

1. Clone:

   git clone https://github.com/obra/superpowers.git ~/.codex/superpowers

2. Create skills symlink:

   mkdir -p ~/.agents/skills
   ln -s ~/.codex/superpowers/skills ~/.agents/skills/superpowers

3. Restart Codex.

4. Verify:

   ls -la ~/.agents/skills/superpowers

## Optional But Recommended

Enable multi-agent skills:

Create or update ~/.codex/config.toml

[features]
multi_agent = true

## Update

cd ~/.codex/superpowers && git pull

## Uninstall

rm ~/.agents/skills/superpowers
rm -rf ~/.codex/superpowers
