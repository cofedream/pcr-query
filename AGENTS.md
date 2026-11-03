# AGENTS.md

## 工作范围

文件和搜索都在仓库目录内进行（`rg`、`git ls-files`、`find .` 用相对路径）。仓库外的信息——部署情况、同机还装了什么插件、别处的配置——直接问用户，不要爬到父目录或 `/` 去找。

## Agent skills

### Issue tracker

Issues and specs live as markdown files under `.scratch/<feature-slug>/`. See `docs/agents/issue-tracker.md`.

### Triage labels

Five canonical roles, default label strings (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` + `docs/adr/` at the repo root. See `docs/agents/domain.md`.
