# `lspkit-add-tool` 使用指南：以加减乘除计算器为例

简体中文 | [English](tutorial.en.md)

这是一份**怎么用 skill** 的指南，不是 API 手册。真正执行时，agent 会加载 `.dsh/skills/lspkit-add-tool/SKILL.md`，按里面的五步流程做；完整代码与逐文件说明在 `.dsh/skills/lspkit-add-tool/references/full-tutorial.md`。

本文用一个「两个数加减乘除」的计算器 `calc`，演示从一句话需求到可验收工具的完整过程。

---

## 1. 前置条件

- 当前仓库是 `D:\GitsProject\LSP_PlayerKit`，并且已拉到包含 `.dsh/skills/lspkit-add-tool/` 的提交（`b53d1ed` 或之后）。
- 使用仓库内 `.venv`（Python 3.9.7），不要用系统 Python：
  ```powershell
  .\.venv\Scripts\python.exe --version
  ```
- 前端依赖已安装（`web/node_modules` 存在）；没有就 `cd web; npm install`。
- 会话工作目录在仓库根（skill 按最近的 `.git` 祖先找项目根）。

---

## 2. skill 怎么被发现

DSH 会自动扫描 `<仓库根>/.dsh/skills/`，skill 名称是 `lspkit-add-tool`，描述里已经写明「新增或改造工具」的触发条件。两种用法：

1. **直接说需求**：描述里包含「新增工具 / 加动作 / 加设置 / 工具不出现在左轨」等语义，agent 应先加载该 skill 再动手。
2. **显式加载**：对 agent 说「用 `lspkit-add-tool` skill 来做」，或调用 `skill` 工具加载 `lspkit-add-tool`。

加载后 agent 会拿到 `SKILL.md` 全文，并知道 resources 的基目录；`references/` 里的文件按需再读，不会一次性塞进上下文。

---

## 3. 先给 agent 一份「需求卡」

skill 的第一步是定 7 件事。以计算器为例：

| 项 | 本例取值 |
|---|---|
| 工具 id | `calc`（合法包名，不能带 `-`） |
| 名称 / 描述 | 数学计算器 / 两个数加、减、乘、除 |
| 动作 | `evaluate(a, b, op)`，`op ∈ {add, sub, mul, div}`，返回 `{expression, result}` |
| 设置 | `decimals`：保留小数位，int，0–8，默认 2 |
| 结果列 | `expression`（string）、`result`（float，4 位） |
| 前端形态 | 左参数右结果/历史；不需要弹窗或画布；图标 `calc`（在 `App.vue` 的 `ICONS` 里新增） |
| 特殊需求 | 除零返回 `DIVIDE_BY_ZERO`；未知动作交给平台 `UNKNOWN_ACTION`；不做长任务/文件 IO |

可以直接把下面这段发给 agent：

```text
用 lspkit-add-tool skill 在 LSP_PlayerKit 中新增「加减乘除计算器」工具：
- id: calc；名称「数学计算器」，描述「两个数加、减、乘、除」
- 动作 evaluate(a, b, op)，op 取 add/sub/mul/div，返回 expression 与 result
- 设置项 decimals（0–8，默认 2），控制结果保留几位小数
- 结果表两列：算式 expression（string）、结果 result（float，4 位）
- 前端左输入右历史，图标 calc（在 App.vue 的 ICONS 里加一项）
- 除以 0 返回 DIVIDE_BY_ZERO；其它非法参数走 INVALID_INPUT / INVALID_PAYLOAD
- 完成后依次跑 check_tool.py calc、pytest tests、npm run build，并做手动冒烟
- 不要提交或推送，等我确认
```

最后一条按需保留。skill 本身只写文件、跑验证，不会自动 commit。

---

## 4. 走一遍：`calc`

### 4.1 Step 1 — 后端

agent 会复制 `src/lspkit/tools/_template` 为 `src/lspkit/tools/calc`，删掉 `__pycache__`，然后改六个模块文件（外加 `core/`）：

```text
src/lspkit/tools/calc/
├─ __init__.py     导出 MANIFEST / HANDLERS / LEGACY
├─ manifest.py     id=calc、icon=calc、order=60、actions=evaluate、两列
├─ schema.py       decimals 字段（int / 0–8 / 默认 2）
├─ defaults.py     DEFAULT_SETTINGS = {"decimals": 2}
├─ actions.py      evaluate_action：params 校验 → ctx.settings → core
├─ legacy.py       原样返回
└─ core/calc.py    OPERATORS + evaluate()，纯函数
```

注册到 `src/lspkit/tools/__init__.py`：

```python
from . import border, calc, material, pearl, puppet, slime
# ...
registry.register(calc.MANIFEST, calc.HANDLERS, calc.LEGACY)
```

关键约定：

- `actions[].id` 必须等于 `HANDLERS` 的键（`evaluate`）；
- `id` 必须是合法 Python 包名，`calc` 可以，`my-tool` 不行；
- 参数校验用 `params.number / choice`，业务错误用 `AppError("DIVIDE_BY_ZERO", "除数不能为 0")`；
- 算法只放 `core/calc.py`，不读设置、不碰 IO。

> 完整代码：`.dsh/skills/lspkit-add-tool/references/full-tutorial.md` 第 2–5 节。

### 4.2 Step 2 — 前端

新增：

```text
web/src/tools/calc/
├─ View.vue
└─ i18n/
   ├─ zh_CN.json
   ├─ zh_TW.json
   └─ en.json
```

`View.vue` 的要点：

- `defineProps<{ tool: ToolDef }>()`，用 `props.tool.id` 调 `callTool`；
- 输入两个数、选择运算符，点「计算」后把 `{expression, result}` 推进历史；
- 结果表用 `<DataTable :columns="tool.columns" :rows="history" :selected="null" />`；
- 错误用 `notifyError(error)`，不要自己拼 toast；
- 样式复用 `web/src/styles/base.css` 的 `.panel / .field / .btn / .input / .mono`。

三语词条至少包含：`calc.name`、`calc.description`、面板标题、字段 label、四个运算符、动作按钮、两列列名、设置分组与 `calc.field.decimals`。

图标：在 `web/src/App.vue` 的 `ICONS` 里加 `calc` 的 24×24 SVG 片段。

> 完整 `View.vue`、JSON 与图标代码：`.dsh/skills/lspkit-add-tool/references/full-tutorial.md` 第 6–8 节。

### 4.3 Step 3 — 测试与登记

三处改动：

1. `tests/test_bridge.py::test_app_state_lists_tools` 的期望列表按 `order` 加 `calc`（order 60，排在最后）：
   ```python
   assert ids == ["pearl", "border", "material", "puppet", "slime", "calc"]
   ```
2. `tests/test_boundaries.py` 的 `TOOL_IDS` 加 `calc`；
3. 新增契约测试：2 + 3 = 5、1 ÷ 0 返回 `DIVIDE_BY_ZERO`、未知动作返回 `UNKNOWN_ACTION`。

### 4.4 Step 4 — 验证

```powershell
.\.venv\Scripts\python.exe .dsh\skills\lspkit-add-tool\scripts\check_tool.py calc
.\.venv\Scripts\python.exe -m pytest tests
cd web; npm run build; cd ..
.\.venv\Scripts\python.exe main.py
```

预期：

| 检查 | 结果 |
|---|---|
| `check_tool.py calc` | 退出码 0，无 `FAIL`（`WARN` 逐条确认） |
| `pytest tests` | 全绿；新增一条契约测试后约 163 项（160 passed / 3 skipped） |
| `npm run build` | 成功，`web/dist` 更新 |
| `main.py` | 左轨出现「数学计算器」；2 + 3 出 5；÷ 0 弹错误提示；设置抽屉能改保留位数 |

自检输出示例（数量随工具不同）：

```text
工具接线自检
  工具 id：calc

[后端]
  PASS 目录存在：src/lspkit/tools/calc
  PASS MANIFEST.id 与目录名一致
  PASS actions 与 HANDLERS 一一对应
  PASS schema 的 1 个 D[...] 默认值都能在 defaults.py 找到
  PASS 已 registry.register
[前端]
  PASS View.vue 存在
  PASS zh_CN 齐全
  PASS 图标 'calc' 已在 App.vue 登记
[测试与登记]
  PASS 已在 test_boundaries.TOOL_IDS 中
  PASS 已在 test_app_state_lists_tools 的期望列表
  PASS 工具清单顺序与 manifest.order 一致
  PASS 存在 tool_call('calc', ...) 契约测试
[规范]
  PASS 没有 import 其他工具
  PASS core/ 保持纯函数

结果：xx passed / 0 warn / 0 fail
结论：通过。
```

`WARN` 的典型来源：

- manifest 里的动作文案没进 i18n，且前端自己画按钮、不读 `tool.actions`（不阻塞）；列文案如果用了 `tool.columns`，缺键会是 `FAIL`；
- `zh_TW` / `en` 还缺词条（会回退简体）；
- `web/dist` 比 `web/src` 旧（需要 build）。

### 4.5 Step 5 — 收尾

只做开发时到这里就结束了。确认 `git status` 只包含预期文件：

```powershell
git status --short
git add src/lspkit/tools/calc src/lspkit/tools/__init__.py web/src/tools/calc web/src/App.vue tests/test_bridge.py tests/test_boundaries.py web/dist
git commit -m "feat: 新增数学计算器工具"
```

不要 `git add -A`；`build/`、`dist/`、`data/`、`packaging/` 都不入库。要发版再加版本号、README、截图、PDF、打包，见 `.dsh/skills/lspkit-add-tool/references/release-appendix.md`。

---

## 5. 验收清单

- [ ] `check_tool.py calc` 无 `FAIL`
- [ ] `pytest tests` 全绿，新增契约测试覆盖 happy path + 非法输入
- [ ] `npm run build` 通过，`web/dist` 已更新
- [ ] 左轨、设置抽屉、动作、错误提示、语言切换都手动验证过
- [ ] `git status` 只含预期文件（没有 `build/`、`dist/`、`data/`、`packaging/`）
- [ ] 没有跨工具 import、`core/` 没有 IO

---

## 6. 常见返工点

| 症状 | 处理 |
|---|---|
| 左轨没有计算器 | 检查注册、包名、启动日志的 import 错误 |
| 点击按钮 `UNKNOWN_ACTION` | `actions[].id` 与 `HANDLERS` 不一致 |
| 设置抽屉没有字段 | `schema.py` 的 `groups` 为空，或工具没注册 |
| 界面出现 `calc.field.a` | i18n 缺键，或没 `npm run build` |
| 改完不生效 | 跑的是旧 `web/dist`；重建，或 `main.py --dev --debug` |
| 校验脚本报缺测试登记 | 把 id 加进 `test_boundaries.TOOL_IDS` 与 `test_app_state` 列表 |
| 测试里工具顺序不对 | 列表按 `manifest.order` 排，不是注册顺序 |

---

## 7. 只改现有工具时

不需要走完整新增流程：

| 需求 | 改动 |
|---|---|
| 加一个动作 | `actions.py` + `manifest.py` 的 `actions`/`HANDLERS` + 前端按钮 + i18n |
| 加一个设置 | `schema.py` + `defaults.py` + i18n；设置抽屉自动生成 |
| 加一列结果 | `core/` 返回字段 + `manifest.columns` + i18n |
| 换图标 | `manifest.icon` + `App.vue` 的 `ICONS` |

改完同样要跑 `check_tool.py <id>`、`pytest`、`npm run build`；如果动了 schema，注意 `version` 与 `legacy.py`。

---

## 8. 文件地图

以下 `references/` 均指 `.dsh/skills/lspkit-add-tool/references/`。

| 想了解 | 看 |
|---|---|
| 执行清单 / 硬门槛 / 故障速查 | `.dsh/skills/lspkit-add-tool/SKILL.md` |
| 计算器完整代码与逐文件说明 | `references/full-tutorial.md` |
| 后端骨架 | `references/backend-wiring.md` |
| 前端骨架 | `references/frontend-wiring.md` |
| 测试与验收 | `references/testing-and-verification.md` |
| 后台任务、文件 IO、持久化 | `references/advanced-patterns.md` |
| 发版 | `references/release-appendix.md` |
| 仓库里的旧版教程 | `ADDING_A_TOOL.md` |

> `ADDING_A_TOOL.md` 和本 skill 有少量出入（工具数量、测试列表、`_template` 的示例 id）；冲突时以 skill 和代码为准。
