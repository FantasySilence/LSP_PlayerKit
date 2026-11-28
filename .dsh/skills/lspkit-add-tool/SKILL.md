---
name: lspkit-add-tool
description: 在 LSP_PlayerKit 仓库中新增或改造一个工具时使用：按平台分层完成后端 tools/<id>、前端 View.vue、三语 i18n、注册、图标、测试、web 构建与自检；含发布（README/截图/PDF/打包）附录。
whenToUse: 用户要新增工具，或给工具加动作、设置项、结果列、图标、语言；或排查「工具不出现在左轨、设置不生效、前端改了不显示、tool_call 报 UNKNOWN_ACTION」时。
---

# LSP_PlayerKit 新工具接入

本 skill 是一份**可执行清单**：照着做能把一个工具从零接到左轨、设置抽屉、结果表与测试里，并跑通构建与自检。完整分步教程（已按当前代码校正）在 `references/full-tutorial.md`；仓库根的 `ADDING_A_TOOL.md` 是较早的同源版本，冲突时以本 skill 为准。

所有路径相对仓库根 `D:\GitsProject\LSP_PlayerKit`。Python 只用仓库内 `.venv`（3.9.7）。

## 0. 先读什么（按需，不要一次全读）

| 目的 | 位置 |
|---|---|
| skill 使用指南（计算器 `calc` 示例） | `docs/tutorial.md`（英文：`docs/tutorial.en.md`） |
| 完整分步教程（计算器 `calc`，含完整代码） | `references/full-tutorial.md` |
| 仓库根的同源旧教程 | `ADDING_A_TOOL.md` |
| 后端脚手架 | `src/lspkit/tools/_template/` |
| 最小工具示例 | `src/lspkit/tools/border/` |
| 多清单 + 文件导入 + 弹窗 | `src/lspkit/tools/material/` |
| 后台长任务 + numpy + 取消 | `src/lspkit/tools/slime/` |
| 可变数据持久化（站点/台账） | `src/lspkit/tools/puppet/` |
| 平台层接口 | `src/lspkit/platform/{registry,schema,params,store}.py`、`src/lspkit/api.py` |

## 1. 开工前先定 7 件事

不要直接开始写代码；先把下面几项问清楚或写进计划，否则后面会返工：

1. **工具 id**：小写、合法 Python 包名，只含 `a-z0-9_`，例如 `calc`、`slime`、`my_tool`。**不能含 `-`**（`_template` 里的 `my-tool` 是反例，直接复制会导致 import 失败）。
2. **三语名称 / 描述**：`<id>.name`、`<id>.description`。
3. **动作清单**：动作 id、按钮文案、payload 字段、返回字段、可预期错误码。
4. **设置项**：key、类型、默认值、范围、单位；能不加就不加（schema 一改就要同步 `defaults.py` 与三语）。
5. **结果表列**：key、类型（`string/int/float`）、小数位；不为空的列才放 `manifest.columns`。
6. **前端形态**：左参数右结果、是否需要弹窗/侧边栏/Canvas/地图；有没有通用组件可复用（`web/src/ui/`）。
7. **是否需要**：长任务进度、文件导入导出、工具自有 JSON 数据。分别见 `references/advanced-patterns.md`。

## 2. 铁律（违反会在测试或审查里被卡）

- **工具之间零 import**：`tools/<a>` 不得 import `tools/<b>`；共用代码只能放 `platform/`。
- **`core/` 是纯函数**：不读文件/设置、不 import `os` / `pathlib` / `json` / `lspkit.platform`；只依赖标准库、numpy 与自己的模块。
- **`platform/` 不放业务**与魔法数字。
- **可预期错误用 `AppError(code, 中文消息, detail)`**；动作返回值必须是 JSON 原生类型（`int/float/str/bool/list/dict`），numpy 标量先 `float()`/`int()`/`tolist()`。
- **id / 后端目录 / `web/src/tools/<id>` 三者完全一致**。
- **Python 3.9**：不要用 3.10+ 语法（`match`、运行期 `X | Y` 联合类型）；注解可用 `from __future__ import annotations`。
- **改前端必须重建**：`cd web; npm run build`，`web/dist` 是入库产物，运行不依赖 Node。
- **pytest 不要加 `-q`**：`pyproject.toml` 已有 `addopts = "-q"`，叠加后看不到汇总。
- **别用 `git add -A`**；`packaging/`、`build/`、`dist/`、`data/` 都不入库。

## 3. 五步流程

### Step 1 — 后端：复制、改名、接线

```powershell
Copy-Item src\lspkit\tools\_template src\lspkit\tools\<id> -Recurse
Remove-Item src\lspkit\tools\<id>\__pycache__ -Recurse -Force
```

然后逐文件替换（清单见 `references/backend-wiring.md`）：

- `manifest.py`：`id`、`name_key`、`description_key`、`icon`、`order`、`version`、`actions`、`columns`；`HANDLERS` 的键与 `actions[].id` 一一对应。
- `schema.py` + `defaults.py`：设置字段与唯一默认值来源；`Field` 的 `label` 是 i18n key。
- `actions.py`：`params.*` 校验 → `ctx.settings("<id>")` → 调 `core/` → 组装 dict；参数错误抛 `AppError`。
- `legacy.py`：无旧格式就原样返回；也可以省略该文件，在 `manifest.py` 里写 `LEGACY = None`（`slime` 就是这样）。
- `__init__.py`：只导出 `MANIFEST / HANDLERS / LEGACY`。
- `src/lspkit/tools/__init__.py`：`from . import ..., <id>` 并 `registry.register(<id>.MANIFEST, <id>.HANDLERS, <id>.LEGACY)`。

快速验证注册（在仓库根执行）：

```powershell
.\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0,'src'); from lspkit.tools import build_registry; print(build_registry().ids())"
```

输出的列表里应出现新 id（顺序按 `manifest.order`）。

### Step 2 — 前端：View + 三语 + 图标

- 新建 `web/src/tools/<id>/View.vue`，`defineProps<{ tool: ToolDef }>()`，用 `props.tool.id` 调 `callTool`，不要硬编码工具名。
- 新建 `web/src/tools/<id>/i18n/{zh_CN,zh_TW,en}.json`，至少覆盖：`name`、`description`、每个动作的 `labelKey`、每个分组/字段的 label、每个列名、enum 选项 label。外壳已有的 `unit.*` 等词条可直接复用（`t()` 会与 `web/src/i18n/*.json` 合并），不必在工具里重复。
- 新图标：在 `web/src/App.vue` 的 `ICONS` 表里加 24×24 SVG 片段，键名与 `manifest.icon` 一致（缺了会回退 `spark`，不易发现）。
- 复用 `web/src/styles/base.css` 的 `.panel / .field / .btn / .input / .mono`；专属组件放工具目录，通用组件才进 `web/src/ui/`。

骨架与约定见 `references/frontend-wiring.md`。

### Step 3 — 测试与登记

至少改两处、加一条契约测试：

1. `tests/test_bridge.py::test_app_state_lists_tools`：把新 id 按**侧边栏顺序**加进 `assert ids == [...]`。
2. `tests/test_boundaries.py`：`TOOL_IDS` 加入新 id（已有 pearl / border / material / puppet / slime）。
3. 在 `tests/test_bridge.py` 加 happy path + 非法参数断言（失败信封，不是异常）。

细节与 fixture 用法见 `references/testing-and-verification.md`。

### Step 4 — 验证（硬门槛，全绿才算完成）

```powershell
# 1) 接线自检：0 个 FAIL
.\.venv\Scripts\python.exe .dsh\skills\lspkit-add-tool\scripts\check_tool.py <id>

# 2) 后端测试
.\.venv\Scripts\python.exe -m pytest tests

# 3) 前端构建（必须）
cd web; npm run build; cd ..

# 4) 手动冒烟（建议）
.\.venv\Scripts\python.exe main.py
```

冒烟检查：左轨出现新工具；设置抽屉能渲染并保存；点按钮有结果；非法输入弹 toast 而不是 traceback；切走再切回状态正常。

> 自检脚本输出 `PASS / WARN / FAIL`；`--strict` 会把 WARN 也当失败。动作/列文案只在 View 真正消费 `tool.actions` / `tool.columns` 时按 FAIL 处理，否则降为 WARN。

### Step 5 — 收尾（发布才做）

版本号、README 中英、截图、PDF、打包、tag/Release 见 `references/release-appendix.md`；只做开发时跳过，但 `web/dist` 必须已重建并入库。

## 4. 验证门槛表

| 门槛 | 命令 | 通过标准 |
|---|---|---|
| 接线自检 | `check_tool.py <id>` | 退出码 0，无 `FAIL` |
| 架构边界 | `pytest tests/test_boundaries.py` | 新工具已进 `TOOL_IDS` 且通过 |
| 工具清单 | `pytest tests/test_bridge.py -k app_state` | 顺序与 `manifest.order` 一致 |
| 全量测试 | `pytest tests` | 全绿（允许 3 条 GUI skip） |
| 前端构建 | `cd web; npm run build` | 无 TS/构建错误，`web/dist` 有新产物 |
| 手动冒烟 | `python main.py` | 左轨、设置、动作、错误提示都正常 |

## 5. 故障速查

| 症状 | 先查 |
|---|---|
| 左轨没有新工具 | 是否 `registry.register`；`tools/__init__.py` 是否 import；启动日志有没有 import 错误 |
| 启动 `KeyError` | `defaults.py` 缺 `schema.py` 用到的 key（含点号路径） |
| 点按钮报 `UNKNOWN_ACTION` | `manifest.actions[].id` 与 `HANDLERS` 键不一致 |
| 设置保存后不生效 / 重启丢 | schema 字段名与 `defaults.py`、`ctx.settings(id)` 的键不一致 |
| 界面显示原始 key | 三语 JSON 缺键，或改完没 `npm run build` |
| 图标空白/不对 | `manifest.icon` 不在 `App.vue` 的 `ICONS` 里 |
| 前端改了没变化 | 用的是旧 `web/dist`：重建；开发时可用 `main.py --dev --debug` |
| `ModuleNotFoundError` | id 带 `-` 或不是合法包名；或漏了注册 import |
| 结果 JSON 序列化失败 | 返回了 numpy 标量/数组；转成 Python 原生类型 |
| 计算卡住界面 | 长任务没有后台化；参考 `tools/slime` 的 `scan_start/status/stop` |
| 测试顺序断言失败 | `test_app_state_lists_tools` 的列表要按 `manifest.order` 排 |

## 6. 按需加载的参考

- `references/full-tutorial.md`：以 `calc` 为例的完整分步教程（后端、前端、i18n、测试、验证）。
- `references/backend-wiring.md`：后端各文件的完整骨架、注册、参数校验、错误码、注释风格。
- `references/frontend-wiring.md`：`View.vue` 骨架、DataTable、设置读取/监听、i18n、图标、样式约定。
- `references/testing-and-verification.md`：要改的测试、契约测试写法、自检脚本输出、冒烟与常见失败。
- `references/advanced-patterns.md`：后台长任务、`ctx.doc_load/doc_save`、文件导入导出、CSV、numpy。
- `references/release-appendix.md`：版本号 5 处、README/截图/PDF、PyInstaller、tag/Release。

## 7. 最小完成定义（DoD）

- [ ] 后端目录齐全，`build_registry().ids()` 含新 id
- [ ] `check_tool.py <id>` 无 FAIL
- [ ] `test_app_state_lists_tools` 与 `test_boundaries.py` 已更新，并有至少一条契约测试
- [ ] 三语词条齐全，图标已登记
- [ ] `pytest tests` 全绿
- [ ] `npm run build` 通过，`web/dist` 已更新
- [ ] `git status` 只含预期文件（没有 `build/`、`dist/`、`data/`、`packaging/`）
