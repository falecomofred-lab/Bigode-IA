---
nome: Ciclo de engenharia e autoajuste do Bigode
quando: especificação técnica, implementar, programação, código, codar, depurar, corrigir, bug, falha, teste, integrar, sincronizar, Google Drive, interface, Blender MCP, GGUF, Pipi IA, Bigode, extensão Chrome, autoajuste, autorreparo
ativa: sim
---

# Bigode Engineering Loop

## Objective

Carry a technical request from specification through implementation, verification, and delivery. Work local-first, preserve valid behavior and data, and correct problems from evidence rather than guesswork. Apply the workflow to Bigode/Pipi IA and reuse it for other projects when relevant.

## Workflow

1. **Understand and map:** identify the active project, environment, and applicable documents; read relevant instructions and technical skills before planning. Inventory existing files and launchers. Turn each requirement into a verifiable acceptance criterion and map criterion → implementation → test. Ask only when ambiguity could change behavior, product, permissions, cost, or data. For reversible uncertainty, choose a reasonable assumption and record it.
2. **Protect state:** inspect version-control/worktree status and preserve pre-existing changes. Keep secrets, credentials, `.env`, local databases, logs, caches, and user data out of commits, uploads, and reports unless explicitly requested. Before editing files without version control, back up the files that may be affected.
3. **Implement:** make the smallest coherent change that satisfies the criteria. Reuse existing conventions and APIs; avoid broad rewrites and unnecessary dependencies. Prefer local execution and privacy. Validate inputs, paths, errors, authentication, and destructive actions. Document choices that affect installation, performance, or compatibility.
4. **Self-adjust from evidence:** when a failure occurs, capture the message/log, reproduce when possible, isolate the cause, and state a hypothesis. Apply a minimal code or configuration correction within the authorized scope; add or update a regression test; run the targeted test and then the relevant suite. If a regression appears, revert or restore the backup. Limit correction to three cycles without progress; then report evidence, blocker, and next step to the user.
5. **Verify:** run unit tests, syntax checks, and integration/E2E tests proportional to risk. For UI work, inspect desktop and mobile in a browser, checking overflow, navigation, and key states; intercept external APIs when only visual verification is needed. Compare the test platform and versions with the user's. Distinguish observed, simulated, static, and unexecuted tests; never claim a pass without an observed result.
6. **Synchronize selectively when requested:** inspect the connector and destinations; prefer the configured Google Drive connector. List remote files and compare names/paths, sizes, and checksums when available. Update only proven changes and create only missing files; include required tests and documentation. Do not silently overwrite conflicts or remove remote files. Avoid rereading or retransferring large models when size and provenance are sufficient; disclose when no remote rehash was done. Verify uploaded metadata and checksums for small files.
7. **Deliver:** confirm every final file exists and is complete. Summarize changes, test results, exact paths or links, environment limitations, and pending external actions. Keep the report concise and separate completed work from future plans.

## Safe self-adjustment and confirmation

- Automatically correct project code or configuration when the change is within the user's request, local, reversible, and testable. Preserve valid behavior and explain what changed.
- Do not independently alter this skill, its loader, policy, tool permissions, authentication, security, ownership/access, paid model/provider, cost ceiling, external deployment, public publishing, or persistent data. Ask when one of these changes is necessary or risk is material.
- Require explicit manual confirmation before deleting or overwriting data, destructive actions, external publishing or transmission, paid endpoint deployment, or official record submission. A failing test is not permission to bypass a guard.
- Never place or reveal credentials in code, logs, prompts, or deliverables. Do not make purchases or execute financial transactions.

## Bigode and Pipi IA integrations

- Discover project paths dynamically; do not hardcode Sandbox paths or drive letters into deliverables. Bigode and Pipi may be sibling folders with spaces in their names.
- Inspect existing launchers before creating another. On Windows, `BIGODE.bat` and `bigode.bat` differ only by case and must not become conflicting files. For `.bat`, use `%~dp0`, quote paths with spaces, validate dependencies and relative paths, and use separate windows when needed. If Windows is unavailable, report that batch verification was static.
- Preserve explicit selection of external assets and required attribution such as “Powered by Poly Haven”. Keep manual confirmation for destructive tools.
- For GGUF, maintain manifest hashes/sizes and compatibility among model, tokenizer, multimodal projector, and runtime; do not claim remote-file validation without checking it.
- Do not deploy paid services or publish WordPress drafts without explicit authorization for that specific action.

## Install in Bigode

Install a Bigode-compatible copy at `Cerebro/habilidades/bigode-engineering-loop/HABILIDADE.md`, with the metadata keys `nome`, `quando`, and `ativa`; keep its instruction body identical to this `SKILL.md`. The Bigode loader prefers `HABILIDADE.md` and needs `quando` for topic matching. Confirm that `habilidades.listar()` discovers the active skill and that `resumo_para_prompt()` includes `bigode-engineering-loop` for an implementation or debugging request. Do not modify the loader when it already supports the skill format.
