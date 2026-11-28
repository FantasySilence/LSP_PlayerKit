# 测试、自检与验收

## 1. 现有测试结构

```text
tests/
├─ conftest.py             公共 fixture（临时数据目录、Api）
├─ test_bridge.py          API 契约：tool_call / settings / 文件 / 存储
├─ test_boundaries.py      架构边界：工具互不 import、core 纯函数
├─ test_store.py           JSON 原子写、备份轮转
├─ test_golden*.py         旧项目数值快照（pearl / border）
├─ test_material_*.py      解析、多清单、装箱
├─ test_puppet_*.py        站点、计划、执行（假 Transport / 虚拟时钟）
├─ test_slime_*.py         种子、掩码、圆环、打分、搜索
├─ test_station_script.py  附赠工具脚本
└─ harness/                真实注入用的聊天栏 stub（GUI 用例，默认 skip）
```

基线（2026-11-28）：**162 项 = 159 passed + 3 skipped**，约 4 秒。3 条 skip 需要真实桌面（`win32gui`），正常。

## 2. 新工具必须改的两处登记

### 2.1 `tests/test_boundaries.py`

```python
TOOL_IDS = ("pearl", "border", "material", "calc")
```

新工具 id 加进去，规则（零 import、core 纯）才会覆盖它。

清单当前是 `pearl / border / material / puppet / slime`；新增工具时把 id 追加进去。

### 2.2 `tests/test_bridge.py::test_app_state_lists_tools`

```python
def test_app_state_lists_tools(api):
    result = api.app_state()
    assert result["ok"] is True
    ids = [tool["id"] for tool in result["data"]["tools"]]
    assert ids == ["pearl", "border", "material", "puppet", "slime", "calc"]
```

**顺序必须等于 `manifest.order` 升序**，不是注册顺序。新工具 `order` 决定插入位置。

## 3. 加一条契约测试

在 `tests/test_bridge.py` 里照现有风格写（fixture 已提供独立临时目录）：

```python
def test_calc_evaluate(api):
    result = api.tool_call("calc", "evaluate", {"a": 2, "b": 3, "op": "add"})
    assert result["ok"] is True
    assert result["data"]["result"] == 5

    bad = api.tool_call("calc", "evaluate", {"a": 1, "b": 0, "op": "div"})
    assert bad["ok"] is False
    assert bad["error"]["code"] == "DIVIDE_BY_ZERO"

    unknown = api.tool_call("calc", "nope", {})
    assert unknown["ok"] is False
    assert unknown["error"]["code"] == "UNKNOWN_ACTION"
```

至少覆盖：

- happy path 的关键字段；
- 一个非法参数 → `ok=False`、错误码正确（不能是 traceback/`INTERNAL`）；
- 一个业务错误分支（如除零、无解、空输入）。

数值类工具若有 golden 快照，先确认输出是否必须逐位不变；**不要为了让测试通过去改 fixtures**，先判断是行为变了还是测试过时。

## 4. 接线自检脚本

```powershell
.\.venv\Scripts\python.exe .dsh\skills\lspkit-add-tool\scripts\check_tool.py <id>
```

它检查：

- 后端必需文件齐全（`legacy.py` 可省略，但要 `LEGACY = None`）、`MANIFEST.id` 与目录一致、id 是合法包名；
- `actions[].id` 与 `HANDLERS` 对应；
- 注册与 `__init__` 导出；
- schema 字段都有 default（值可以引用 `constants.py` 的常量）；
- 三语词条覆盖 manifest/schema；外壳 `web/src/i18n/*.json` 的词条会与工具词典合并后再判断；动作/列文案只在 View 消费 `tool.actions` / `tool.columns` 时才按 FAIL，否则 WARN；
- 图标已登记、`View.vue` 存在；
- `test_boundaries.py` / `test_app_state_lists_tools` 已登记，顺序按 `manifest.order` 校验；
- 工具互不 import、`core/` 无 IO；
- `web/dist` 是否比 `web/src` 新。

输出 `PASS / WARN / FAIL`；有 `FAIL` 时退出码 1。`WARN` 不一定错误（例如动作文案未消费、英文词条还没补），但应逐条确认。`--strict` 会把 `WARN` 也当失败。

## 5. 完整验收命令

```powershell
# 接线
.\.venv\Scripts\python.exe .dsh\skills\lspkit-add-tool\scripts\check_tool.py <id>

# 单文件快跑
.\.venv\Scripts\python.exe -m pytest tests\test_bridge.py tests\test_boundaries.py

# 全量（不要加 -q！pyproject 已有 addopts = "-q"）
.\.venv\Scripts\python.exe -m pytest tests

# 前端构建
cd web; npm run build; cd ..

# 启动冒烟
.\.venv\Scripts\python.exe main.py
```

可选的真实注入用例（会抢焦点几秒，仅 Windows 桌面）：

```powershell
$env:LSPKIT_GUI_TEST = "1"
.\.venv\Scripts\python.exe -m pytest tests\test_puppet_win32.py -q -s
```

## 6. 手动冒烟清单

1. 左轨出现新工具，图标正确，标题与描述是当前语言。
2. 设置抽屉出现新工具的设置分组；改值保存、重启后仍生效；「恢复默认」正常。
3. 主按钮能出结果；结果表列名/小数位/排序正确。
4. 非法输入（空、负数、超范围、非数字）弹 toast，不出现 traceback 或白屏。
5. 切换语言，界面文案跟着变（没有原始 key）。
6. 切到别的工具再切回，状态合理（不要求保留全部临时输入）。
7. 深色/浅色主题下没有看不清的文字或边框。
8. 窗口拉伸到最小尺寸时布局不溢出。

## 7. 常见失败对照

| 现象 | 原因 / 处理 |
|---|---|
| `ModuleNotFoundError: lspkit.tools.<id>` | 目录名不是合法包名（带 `-`），或没在 `tools/__init__.py` import |
| `ValueError: tool already registered` | 注册了两次 |
| `KeyError` 启动即崩 | `defaults.py` 缺 schema 用到的 key |
| `assert ids == [...]` 失败 | 新 id 没加，或顺序没按 `manifest.order` |
| `test_boundaries` 失败 | import 了别的工具，或 `core/` 引了 `os/pathlib/json/platform` |
| 前端构建报 TS 错 | `ToolDef`/`ColumnDef` 字段名拼错；`tool.columns` 可能为 undefined |
| 页面白屏 | 控制台看 Vue 报错；常见是 props 类型或模板变量未定义 |
| 点按钮无反应 | `busy` 卡住、`callTool` 的 action 名拼错、后端 `UNKNOWN_ACTION` |
| 改动不生效 | 没 `npm run build`，或从旧 `dist` 启动 |
| 导出 CSV 中文乱码 | `file_save_text` 的 `bom` 传了 `false`；Excel 需要 BOM |
| 长任务把窗口卡死 | 计算在 `tool_call` 里同步跑；改后台线程 + 轮询 |

## 8. 提交前检查

```powershell
git status --short
git diff --stat
```

- 只应有：工具后端目录、`tools/__init__.py`、前端工具目录、`App.vue`（图标时）、三语 JSON、测试、`web/dist`。
- 不应有：`build/`、`dist/`、`data/`、`packaging/`、`__pycache__/`、临时脚本。
- 不要 `git add -A`；按路径显式 `git add`。
