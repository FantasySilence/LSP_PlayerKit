# `lspkit-add-tool` Usage Guide: Building an Add / Subtract / Multiply / Divide Calculator

English | [简体中文](tutorial.md)

This guide explains **how to use the skill**, not the API. When the task runs, the agent loads `.dsh/skills/lspkit-add-tool/SKILL.md` and follows its five-step workflow. The skill body and reference prose are currently in Chinese; paths, commands and code stay the same for English readers. The complete code and file-by-file explanations live in `.dsh/skills/lspkit-add-tool/references/full-tutorial.md`.

The example is a small calculator `calc` that adds, subtracts, multiplies or divides two numbers, taking you from a one-paragraph request to an accepted tool.

---

## 1. Prerequisites

- The repository is `D:\GitsProject\LSP_PlayerKit`, checked out at a commit that contains `.dsh/skills/lspkit-add-tool/` (`b53d1ed` or later).
- Use the repository virtual environment (`.venv`, Python 3.9.7), not the system Python:
  ```powershell
  .\.venv\Scripts\python.exe --version
  ```
- Frontend dependencies are installed (`web/node_modules` exists); otherwise run `cd web; npm install`.
- The session working directory is the repository root (the skill finds the project root through the nearest `.git` ancestor).

---

## 2. How the skill is discovered

DSH scans `<repo root>/.dsh/skills/` automatically. The skill is named `lspkit-add-tool`, and its description states when it should be used. There are two ways to invoke it:

1. **Describe the task directly.** If the request mentions adding a tool, adding an action or setting, or a tool that does not appear in the left rail, the agent should load this skill before acting.
2. **Load it explicitly.** Ask the agent to use the `lspkit-add-tool` skill, or call the `skill` tool with `lspkit-add-tool`.

Once loaded, the agent receives the full `SKILL.md` and the resource base directory. Files under `references/` are read only on demand, so the whole skill is not pushed into context at once.

---

## 3. Give the agent a requirement card

The first step of the skill is to settle seven decisions. For the calculator:

| Item | Value for this example |
|---|---|
| Tool id | `calc` (a valid Python package name; hyphens are not allowed) |
| Name / description | Math Calculator / Add, subtract, multiply and divide two numbers |
| Actions | `evaluate(a, b, op)` with `op ∈ {add, sub, mul, div}`, returning `{expression, result}` |
| Settings | `decimals`: number of decimal places, int, 0–8, default 2 |
| Result columns | `expression` (string), `result` (float, 4 digits) |
| Frontend shape | Inputs on the left, result/history on the right; no dialog or canvas; new `calc` icon in `App.vue` `ICONS` |
| Special requirements | Division by zero returns `DIVIDE_BY_ZERO`; unknown actions fall through to the platform's `UNKNOWN_ACTION`; no long-running jobs or file I/O |

You can send the following request to the agent:

```text
Use the lspkit-add-tool skill to add an "add/subtract/multiply/divide calculator" tool to LSP_PlayerKit:
- id: calc; name "Math Calculator", description "Add, subtract, multiply and divide two numbers"
- Action evaluate(a, b, op), where op is add/sub/mul/div, returning expression and result
- Setting decimals (0–8, default 2) controlling how many decimal places the result keeps
- Two result columns: expression (string) and result (float, 4 digits)
- Frontend: inputs on the left, history on the right; add a calc icon to App.vue ICONS
- Division by zero returns DIVIDE_BY_ZERO; other invalid input uses INVALID_INPUT / INVALID_PAYLOAD
- After implementation run check_tool.py calc, pytest tests, npm run build, and do a manual smoke test
- Do not commit or push; wait for my confirmation
```

Keep the last line only if you want it. The skill writes files and runs checks; it does not commit by itself.

---

## 4. Walkthrough: `calc`

### 4.1 Step 1 — Backend

The agent copies `src/lspkit/tools/_template` to `src/lspkit/tools/calc`, removes `__pycache__`, and edits six module files (plus `core/`):

```text
src/lspkit/tools/calc/
├─ __init__.py     export MANIFEST / HANDLERS / LEGACY
├─ manifest.py     id=calc, icon=calc, order=60, actions=evaluate, two columns
├─ schema.py       decimals field (int / 0–8 / default 2)
├─ defaults.py     DEFAULT_SETTINGS = {"decimals": 2}
├─ actions.py      evaluate_action: params → ctx.settings → core
├─ legacy.py       return the input unchanged
└─ core/calc.py    OPERATORS + evaluate(), pure functions
```

Register it in `src/lspkit/tools/__init__.py`:

```python
from . import border, calc, material, pearl, puppet, slime
# ...
registry.register(calc.MANIFEST, calc.HANDLERS, calc.LEGACY)
```

Key rules:

- `actions[].id` must match a key in `HANDLERS` (`evaluate`);
- The id must be a valid Python package name: `calc` works, `my-tool` does not;
- Validate input with `params.number` / `params.choice`; raise business errors with `AppError("DIVIDE_BY_ZERO", "除数不能为 0")`;
- Keep the algorithm in `core/calc.py`; it must not read settings or touch I/O.

> Complete code: `.dsh/skills/lspkit-add-tool/references/full-tutorial.md`, sections 2–5.

### 4.2 Step 2 — Frontend

Add:

```text
web/src/tools/calc/
├─ View.vue
└─ i18n/
   ├─ zh_CN.json
   ├─ zh_TW.json
   └─ en.json
```

`View.vue` essentials:

- `defineProps<{ tool: ToolDef }>()`, then call `callTool` with `props.tool.id`;
- Two number inputs and an operator select; clicking Calculate appends `{expression, result}` to the history;
- The result table uses `<DataTable :columns="tool.columns" :rows="history" :selected="null" />`;
- Show errors with `notifyError(error)` instead of building a toast manually;
- Reuse `.panel / .field / .btn / .input / .mono` from `web/src/styles/base.css`.

The three locale files must at least cover `calc.name`, `calc.description`, panel titles, field labels, the four operators, the action button, both column names, the settings group and `calc.field.decimals`.

Icon: add a 24×24 SVG fragment for `calc` to `ICONS` in `web/src/App.vue`.

> Complete `View.vue`, JSON and icon code: `.dsh/skills/lspkit-add-tool/references/full-tutorial.md`, sections 6–8.

### 4.3 Step 3 — Tests and registration

Three changes:

1. Add `calc` to the expected list in `tests/test_bridge.py::test_app_state_lists_tools`, in `order` position (order 60, so last):
   ```python
   assert ids == ["pearl", "border", "material", "puppet", "slime", "calc"]
   ```
2. Add `calc` to `TOOL_IDS` in `tests/test_boundaries.py`;
3. Add a contract test: 2 + 3 = 5, 1 ÷ 0 returns `DIVIDE_BY_ZERO`, an unknown action returns `UNKNOWN_ACTION`.

### 4.4 Step 4 — Verify

```powershell
.\.venv\Scripts\python.exe .dsh\skills\lspkit-add-tool\scripts\check_tool.py calc
.\.venv\Scripts\python.exe -m pytest tests
cd web; npm run build; cd ..
.\.venv\Scripts\python.exe main.py
```

Expected:

| Check | Result |
|---|---|
| `check_tool.py calc` | Exit code 0, no `FAIL` (review each `WARN`) |
| `pytest tests` | All green; roughly 163 tests after adding one contract test (160 passed / 3 skipped) |
| `npm run build` | Succeeds and updates `web/dist` |
| `main.py` | The left rail shows "Math Calculator"; 2 + 3 shows 5; ÷ 0 shows an error toast; the settings drawer changes decimal places |

The checker prints Chinese. A passing run looks like this (labels translated for readability):

```text
Tool wiring self-check
  Tool id: calc

[Backend]
  PASS directory exists: src/lspkit/tools/calc
  PASS MANIFEST.id matches the directory name
  PASS actions and HANDLERS match one-to-one
  PASS all 1 D[...] default(s) in schema exist in defaults.py
  PASS registry.register is present
[Frontend]
  PASS View.vue exists
  PASS zh_CN covers the required keys
  PASS icon 'calc' is registered in App.vue
[Tests and registration]
  PASS listed in test_boundaries.TOOL_IDS
  PASS listed in test_app_state_lists_tools
  PASS tool order matches manifest.order
  PASS contract test tool_call('calc', ...) exists
[Rules]
  PASS no imports from other tools
  PASS core/ stays pure

Result: xx passed / 0 warn / 0 fail
Conclusion: passed.
```

Typical `WARN` sources:

- manifest action labels are missing from i18n and the frontend draws its own buttons instead of reading `tool.actions` (non-blocking); missing column keys are `FAIL` when the view uses `tool.columns`;
- `zh_TW` / `en` still lack some keys (they fall back to Simplified Chinese);
- `web/dist` is older than `web/src` (run the build).

### 4.5 Step 5 — Wrap up

For development-only work this is the end. Make sure `git status` contains only the expected files:

```powershell
git status --short
git add src/lspkit/tools/calc src/lspkit/tools/__init__.py web/src/tools/calc web/src/App.vue tests/test_bridge.py tests/test_boundaries.py web/dist
git commit -m "feat: 新增数学计算器工具"
```

Do not use `git add -A`; `build/`, `dist/`, `data/` and `packaging/` are not tracked. For a release, also bump the version, update README and screenshots, regenerate the PDFs and package the app; see `.dsh/skills/lspkit-add-tool/references/release-appendix.md`.

---

## 5. Acceptance checklist

- [ ] `check_tool.py calc` reports no `FAIL`
- [ ] `pytest tests` is all green and the new contract test covers the happy path plus invalid input
- [ ] `npm run build` succeeds and `web/dist` is updated
- [ ] The left rail, settings drawer, action, error toast and language switching were verified manually
- [ ] `git status` contains only the expected files (no `build/`, `dist/`, `data/`, `packaging/`)
- [ ] No cross-tool imports and no I/O in `core/`

---

## 6. Common rework points

| Symptom | Fix |
|---|---|
| No calculator in the left rail | Check registration, the package name, and import errors in the startup log |
| Clicking the button returns `UNKNOWN_ACTION` | `actions[].id` does not match `HANDLERS` |
| The settings drawer has no fields | `schema.py` has an empty `groups`, or the tool is not registered |
| The UI shows `calc.field.a` | Missing i18n key, or the frontend was not rebuilt |
| Changes do not take effect | The app is serving an old `web/dist`; rebuild, or run `main.py --dev --debug` |
| The checker reports missing test registration | Add the id to `test_boundaries.TOOL_IDS` and the `test_app_state` list |
| Tool order in tests is wrong | The list follows `manifest.order`, not registration order |

---

## 7. Changing an existing tool

You do not need the full new-tool flow:

| Need | Change |
|---|---|
| Add an action | `actions.py` + `manifest.py` `actions`/`HANDLERS` + a frontend button + i18n |
| Add a setting | `schema.py` + `defaults.py` + i18n; the settings drawer is generated automatically |
| Add a result column | A field returned from `core/` + `manifest.columns` + i18n |
| Change the icon | `manifest.icon` + `ICONS` in `App.vue` |

Afterwards still run `check_tool.py <id>`, `pytest` and `npm run build`; if you changed the schema, review `version` and `legacy.py`.

---

## 8. File map

All `references/` paths below are under `.dsh/skills/lspkit-add-tool/references/`.

| To learn about | Read |
|---|---|
| Execution checklist, hard gates, troubleshooting | `.dsh/skills/lspkit-add-tool/SKILL.md` |
| Complete calculator code and file-by-file notes (Chinese prose) | `references/full-tutorial.md` |
| Backend skeleton | `references/backend-wiring.md` |
| Frontend skeleton | `references/frontend-wiring.md` |
| Tests and verification | `references/testing-and-verification.md` |
| Background jobs, file I/O, persistence | `references/advanced-patterns.md` |
| Release process | `references/release-appendix.md` |
| The repository's older guide | `ADDING_A_TOOL.md` |

> `ADDING_A_TOOL.md` differs slightly from this skill (tool count, test list, the example id in `_template`). When they disagree, the skill and the code win.
