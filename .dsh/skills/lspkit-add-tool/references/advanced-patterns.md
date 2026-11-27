# 进阶模式（按需）

新工具如果只是「输入 → 计算 → 表格」，前四个参考文件就够了。遇到下面场景再读本节。

## 1. 后台长任务（`*_start / *_status / *_stop`）

适用：扫描几百万点、批量生成、批量执行——单次 `tool_call` 超过 ~1 秒就会让界面明显卡顿。

参考实现：`src/lspkit/tools/slime/actions.py`（精确扫描）与 `src/lspkit/tools/puppet/actions.py`（分批执行）。

骨架：

```python
import threading
import uuid

_TASKS: dict[str, dict] = {}
_LOCK = threading.Lock()
_MAX_KEEP = 10          # 只保留最近 N 个已结束任务，防止内存增长


def scan_start_action(payload: dict, ctx) -> dict:
    settings = ctx.settings("<id>")
    # 1) 参数在启动前校验完，线程里不要再碰前端 payload
    params_checked = ...

    task_id = uuid.uuid4().hex
    cancel = threading.Event()
    record = {"state": "running", "progress": 0.0, "result": None, "error": None}
    with _LOCK:
        _TASKS[task_id] = {"record": record, "cancel": cancel}
        _prune_old_tasks()

    def worker() -> None:
        try:
            # 2) 分块循环，每块检查 cancel 并更新进度
            for done, total in chunks:
                if cancel.is_set():
                    record["state"] = "aborted"
                    return
                record["progress"] = done / total
            record["result"] = native_json_result
            record["state"] = "done"
        except Exception as exc:          # 线程里的异常不能抛给调用方
            record["error"] = {"type": type(exc).__name__, "message": str(exc)}
            record["state"] = "failed"

    # 3) daemon 线程：进程退出不阻塞
    threading.Thread(target=worker, daemon=True, name=f"<id>-{task_id}").start()
    return {"taskId": task_id}


def scan_status_action(payload: dict, ctx) -> dict:
    task_id = params.payload_dict(payload)["taskId"]
    with _LOCK:
        task = _TASKS.get(task_id)
        if task is None:
            raise AppError("UNKNOWN_TASK", "任务不存在或已过期")
        # 4) 浅拷贝快照，避免一边序列化一边被写
        snapshot = dict(task["record"])
    return snapshot


def scan_stop_action(payload: dict, ctx) -> dict:
    task_id = payload["taskId"]
    with _LOCK:
        task = _TASKS.get(task_id)
    if task is not None:
        task["cancel"].set()
    return {"stopping": True}
```

约定：

- 启动动作**立刻返回** `taskId`，不做重活。
- 线程只写 `record` 字段；读取时在锁内浅拷贝。
- 取消在分块/分批边界检查，别用 `Thread.kill`。
- 结果必须是 JSON 原生；numpy 数组 `.tolist()`，标量 `float()`。
- 已结束任务保留有限个；超出后从最老的删。
- 前端 200–500ms 轮询；组件卸载清理定时器但**不要**自动 stop（切回来要能接回）。
- 测试：用虚拟时钟 / 假 Transport（见 `tests/test_puppet_*`），避免真的 sleep。

## 2. 工具自有 JSON 数据（`ctx.doc_load` / `ctx.doc_save`）

适用：站点、台账、草稿、最近记录——形状可变、不适合塞进 settings。

```python
def stations_load_action(payload: dict, ctx) -> dict:
    doc = ctx.doc_load("puppet", "stations", {"version": 1, "stations": []})
    return {"stations": doc.get("stations", [])}


def stations_save_action(payload: dict, ctx) -> dict:
    data = {"version": 1, "stations": payload["stations"]}
    ctx.doc_save("puppet", "stations", data)
    return {"saved": True}
```

- 落盘：`data/settings/<id>_<name>.json`，复用原子写/备份，会进配置包。
- `doc_load` 的 `default` 必须给稳定结构，文件损坏时能退回。
- 只存“用户资产”（站点、台账）；纯偏好仍进 schema。

## 3. 文件导入 / 导出

设计：**前端选文件拿文本，动作只收文本**；`core/` 永远不碰文件。

```ts
const picked = await invoke<{ cancelled?: boolean; name: string; text: string }>('file_open_text')
if (!picked.cancelled) {
  const data = await callTool(props.tool.id, 'parse', { text: picked.text, name: picked.name })
}
```

- 多选：`invoke('file_open_texts')` → `{ files: [{name, text}] }`。
- 导出：`invoke('file_save_text', filename, content, '', true)`；CSV 用 `bom=true`，JSON 用 `bom=false`。
- 大文件：`api.py` 有大小上限（`MAX_TEXT_FILE_BYTES` / `MAX_LITEMATIC_BYTES`），超限会返回错误信封。
- 解析失败要返回可读错误（`INVALID_FILE` / 自定义码）并在 `warnings` 里给行号，别整体抛异常。

## 4. numpy / 大数组

- 只在 `core/` 用 numpy；`actions.py` 负责转原生类型。
- PyInstaller 能静态收集 numpy；不要动态 import。
- 大矩阵/权重表可缓存（`slime` 按 `(inner, outer)` 缓存 FFT 权重），但缓存键要有限、可预期，避免无限增长。
- 进度里不要频繁跨线程传大数组；传计数与最终结果。

## 5. 多语言相关的计算

如果结果里的名称要跟界面语言走（如材料名），把 `locale` 作为 payload 字段从 `View.vue` 传下来；切换语言时前端重新调用动作。不要在 `core/` 里读界面语言或设置。

## 6. 剪贴板 / 打开链接

```ts
await invoke('clipboard_write', text)
await invoke('open_external', 'https://example.com')
```

WebView2 里 `navigator.clipboard` 不稳定，统一走后端。

## 7. 前端本地状态

- 最近使用、折叠状态、上次选择工具内的页签：`localStorage` 可以，但键名前缀用工具 id（如 `slime.seedHistory`）。
- 需要跨设备/进配置包的用户偏好：放 settings schema。
- 需要跨会话保留的业务数据：`ctx.doc_load/doc_save`。

## 8. 什么时候不该做成新工具

- 只是给现有工具加一个动作/设置/列 → 改现有目录即可（映射见主 SKILL 的速查）。
- 逻辑与现有工具强耦合、需要共享大量内部状态 → 先考虑抽到 `platform/`，而不是工具间 import。
- 一次性脚本 → 放 `src/tool_bundles/`（独立单文件，不 import lspkit），不要进主应用的左轨。
