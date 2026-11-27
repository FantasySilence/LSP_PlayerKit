# 后端接线（`src/lspkit/tools/<id>/`）

## 1. 目录与职责

```text
src/lspkit/tools/<id>/
├─ __init__.py     只导出 MANIFEST / HANDLERS / LEGACY
├─ manifest.py     工具声明：id、三语键、图标、排序、动作、结果列、schema
├─ schema.py       设置字段（Group → Field），决定设置抽屉长什么样
├─ defaults.py     出厂默认值：schema 里 default 的唯一来源
├─ actions.py      对外动作：参数校验 + 读设置 + 调 core + 组装返回值
├─ legacy.py       旧配置迁移（无历史格式可省略，在 manifest 写 LEGACY = None）
├─ constants.py    可选：纯数据常量（阈值、正则、固定步长）
└─ core/           可选但推荐：纯计算，不碰 IO / 设置 / 平台
   └─ <topic>.py
```

一次调用：

```text
View.vue → callTool('<id>', '<action>', payload)
  → pywebview.api.tool_call(tool, action, payload)
    → api.Api.tool_call → Registry.call
      → actions.<handler>(payload, ctx)
        ├─ ctx.settings('<id>')
        └─ core.<fn>(...)
  ← { ok: true, data }
```

## 2. 文件头注释（与仓库一致）

仓库里每个 `.py` 都有固定文件头；新文件照抄并把 `@Descript` 换掉：

```python
# =================================== #
# @Author: <你的名字>                 #
# @Time: 2026-11-28                   #
# @IDE: Visual Studio Code & PyCharm  #
# @Python: 3.9.7                      #
# =================================== #
# @Descript: <一句话职责>             #
# =================================== #
```

正文用 `# ------ 小节 ------ #` 分节；函数写中文 docstring（参数/返回/异常/单位）。现有注释是学习向的，保持同等密度即可。

## 3. `manifest.py`

```python
from lspkit.platform.registry import ToolManifest

from .actions import evaluate_action
from .legacy import convert
from .schema import SCHEMA

MANIFEST = ToolManifest(
    id="calc",                       # 必须与目录名、web/src/tools/<id> 一致
    name_key="calc.name",
    description_key="calc.description",
    icon="spark",                    # 必须是 App.vue 的 ICONS 键
    order=45,                        # 侧边栏升序：pearl 10 / border 20 / material 30 / puppet 40 / slime 50
    version="0.1.0",
    schema=SCHEMA,
    actions=[
        {"id": "evaluate", "labelKey": "calc.action.evaluate"},
    ],
    columns=[
        {"key": "expression", "nameKey": "calc.col.expression", "type": "string"},
        {"key": "result", "nameKey": "calc.col.result", "type": "float", "digits": 4},
    ],
)

HANDLERS = {"evaluate": evaluate_action}
LEGACY = convert
```

要点：

- `actions[].id` 与 `HANDLERS` 的键一一对应，否则前端点击报 `UNKNOWN_ACTION`。
- 只把**界面上要显示**的动作放进 `actions`；仅供内部/测试调用的动作可以只放 `HANDLERS`（`border.forecast` 就是这种）。
- `columns[].key` 必须与动作返回的 `items[]`/`rows[]` 字段对齐；`type` 取 `string/int/float`，浮点可加 `digits`。
- `icon` 缺省会回退成 `spark`，不会报错，所以务必肉眼确认。

## 4. `defaults.py` + `schema.py`

`defaults.py` 是默认值的**唯一来源**，键名与 `Field.key` 完全一致（支持点号嵌套）。值可以是字面量，也可以引用 `constants.py` 里的常量（`slime` / `puppet` 都这样做）：

```python
from .constants import DEFAULT_EXACT_CHUNKS

DEFAULT_SETTINGS = {
    "decimals": 2,
    "flat": {"gain": 0.6},
    "exactLimit": DEFAULT_EXACT_CHUNKS,
}
```

`schema.py`：

```python
from lspkit.platform.schema import Field, Group, SettingsSchema

from .defaults import DEFAULT_SETTINGS as D

SCHEMA = SettingsSchema(
    version=1,
    groups=[
        Group(
            "basic",
            "calc.settings.basic",
            [
                Field("decimals", "calc.field.decimals", "int", D["decimals"], 0, 8, 1, unit="位"),
                Field("mode", "calc.field.mode", "enum", "add", options=[
                    {"value": "add", "label": "calc.option.add"},
                    {"value": "sub", "label": "calc.option.sub"},
                ]),
                Field("exportDir", "calc.field.exportDir", "path", ""),
            ],
        ),
    ],
)
```

`Field` 的参数顺序是 `key, label, type, default, min, max, step, digits, unit`，其余 `options` / `hint` 用关键字。类型：

| type | 控件 | 备注 |
|---|---|---|
| `int` / `float` | 数字输入 | `min/max` 闭区间，`step` 步进，`digits` 只影响显示 |
| `bool` | 勾选框 | 字符串按 `1/true/yes/on` 视为真 |
| `enum` | 下拉 | `options=[{"value","label"}]`，`label` 是 i18n key |
| `string` | 文本框 | 原样 `str()` |
| `path` | 文本框 + 选择目录 | 只做文本处理，有效性由使用方检查 |

**改字段结构时把 `version` 递增**，并在 `legacy.py` 做键名/取值迁移；旧配置会先过 `convert` 再过 `SettingsSchema.validate`。

`Field.label` 会出现在 `INVALID_SETTING` 的中文错误里（现有实现直接拼 label），所以它应保持为可读的 i18n key/文案，不要写内部字段名。

## 5. `actions.py`

```python
from lspkit.errors import AppError
from lspkit.platform import params

from .core.calc import OPERATORS, evaluate


def evaluate_action(payload: dict, ctx) -> dict:
    settings = ctx.settings("calc")

    a = params.number(payload, "a", label="第一个数")
    b = params.number(payload, "b", label="第二个数", minimum=-1e9, maximum=1e9)
    op = params.choice(payload, "op", tuple(OPERATORS), default="add")

    try:
        value = evaluate(a, b, op)
    except ZeroDivisionError:
        raise AppError("DIVIDE_BY_ZERO", "除数不能为 0") from None

    return {
        "expression": f"{a:g} {OPERATORS[op]} {b:g}",
        "result": round(value, int(settings["decimals"])),
    }
```

约定：

- `params.number / integer / choice / obj / payload_dict` 负责校验；缺失或类型错误抛 `INVALID_PAYLOAD` / `INVALID_INPUT` 信封，不会把 traceback 漏给前端。
- 可预期业务错误用 `AppError(稳定的大写错误码, 中文消息, detail)`；错误码定了就别改，前端可能按码分支。
- 动作只做「取参数、读设置、调 core、组装」；算法一律下沉到 `core/`。
- 返回必须 JSON 原生；numpy 标量用 `float()` / `int()`，数组用 `.tolist()`。

`params` 速查：

| 函数 | 用途 |
|---|---|
| `number(payload, key, default=, minimum=, maximum=, label=)` | 取 float，带闭区间 |
| `integer(...)` | 取 int，拒绝真小数 |
| `choice(payload, key, options, default=)` | 枚举 |
| `obj(payload, key)` | 必填嵌套对象 |
| `payload_dict(payload)` | 统一 payload 为 dict |

## 6. `legacy.py`

```python
from __future__ import annotations


def convert(raw: dict) -> dict:
    """旧版设置 → 当前 schema；无历史格式时原样返回。"""
    return raw
```

没有历史格式时，可以不放这个文件，直接在 `manifest.py` 写 `LEGACY = None`（`slime` 的做法），`__init__.py` 照常导出 `LEGACY`。

需要迁移时做键名映射与取值转换，保持幂等；不要在这里补默认值（`SettingsSchema.validate` 会补）。

## 7. `__init__.py`

```python
from .manifest import HANDLERS, LEGACY, MANIFEST

__all__ = ["MANIFEST", "HANDLERS", "LEGACY"]
```

不要在 `__init__.py` 写逻辑（会引入循环 import）。

## 8. 注册

`src/lspkit/tools/__init__.py`：

```python
from . import border, calc, material, pearl, puppet, slime


def build_registry() -> Registry:
    registry = Registry()
    registry.register(pearl.MANIFEST, pearl.HANDLERS, pearl.LEGACY)
    # ...
    registry.register(calc.MANIFEST, calc.HANDLERS, calc.LEGACY)
    return registry
```

注意：

- `_template` **不要**注册。
- 注册顺序不影响侧边栏（`Registry.ids()` 按 `manifest.order` 排），但会影响 `test_app_state_lists_tools` 的期望列表——那里要按 order 写。
- 注册后 `import` 失败通常是 id 不是合法包名（含 `-`）或文件语法错误。

快速检查：

```powershell
.\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0,'src'); from lspkit.tools import build_registry; print(build_registry().ids())"
```

## 9. 可选：工具自有数据（`ctx.doc_load/doc_save`）

设置之外的变长 JSON（站点、台账、草稿）不要塞进 settings，用平台文档接口：

```python
def stations_load_action(payload: dict, ctx) -> dict:
    return {"stations": ctx.doc_load("puppet", "stations", {"stations": []})["stations"]}

def stations_save_action(payload: dict, ctx) -> dict:
    data = {"version": 1, "stations": payload["stations"]}
    ctx.doc_save("puppet", "stations", data)
    return {"saved": True}
```

落盘位置是 `data/settings/<id>_<name>.json`，同样有原子写与备份，并会进配置包。适合：站点/台账/最近记录/草稿；不适合：纯用户偏好（用 schema）。

## 10. 可选：长任务（后台线程 + 轮询）

`tool_call` 里跑几十秒会卡住前端调用。参考 `tools/slime/actions.py`：

- 模块级 `_TASKS` + `threading.Lock` 保存任务；
- `*_start` 起 daemon 线程并立刻返回 `taskId`；
- `*_status` 加锁取快照（浅拷贝 record），返回 `state/progress/result`；
- `*_stop` 置取消事件，线程在分块边界退出并标 `aborted`。

前端按 200–500ms 轮询 `*_status`，切走再切回可接回任务。完整骨架见 `advanced-patterns.md`。

## 11. 单位、常量与 Python 3.9

- 物理/界面参数放 `constants.py`，每个常量注明单位（方块 / 区块 / gt / 秒），不要在 `actions.py` 或 `core/` 写魔法数字。
- 用户可调的值放 `schema.py` + `defaults.py`，不要混进 `constants.py`。
- 环境是 Python 3.9：不用 `match`，运行期联合类型用 `Optional[...]`/`Union[...]`；类型注解可依赖 `from __future__ import annotations`。
- numpy 可以出现在 `core/`（`slime` 就是），但动作返回值要转成原生类型；PyInstaller 会静态收集，正常 import 即可。

## 12. 后端完成自检

```powershell
.\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0,'src'); from lspkit.tools import build_registry; r=build_registry(); print(r.ids()); print(r.manifest('<id>')['actions'])"
.\.venv\Scripts\python.exe -m pytest tests\test_boundaries.py
.\.venv\Scripts\python.exe .dsh\skills\lspkit-add-tool\scripts\check_tool.py <id>
```

期望：id 在列表里；actions 与预期一致；boundaries 通过；自检无 FAIL。
