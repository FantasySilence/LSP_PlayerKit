# 前端接线（`web/src/tools/<id>/`）

## 1. 前端结构

```text
web/src/
├─ App.vue                外壳：左轨、命令栏、设置/关于、ICONS 图标表
├─ platform/
│  ├─ bridge.ts            invoke / callTool，拆 {ok,data|error} 信封
│  ├─ tools.ts             import.meta.glob('../tools/*/View.vue') 自动发现视图
│  ├─ settings.ts          settings 缓存 + loadSettings/saveSettings/resetSettings
│  ├─ i18n.ts              合并 web/src/i18n/*.json 与 tools/*/i18n/*.json
│  ├─ toast.ts             notify / notifyError
│  └─ types.ts             ToolDef / ColumnDef / SchemaDef
├─ ui/                     通用组件（DataTable、CompassRose、ToastHost）
└─ tools/<id>/
   ├─ View.vue             工具页面（必须）
   ├─ i18n/zh_CN.json      简体中文（必须）
   ├─ i18n/zh_TW.json      繁体中文（必须，可先机翻）
   ├─ i18n/en.json         英文（必须）
   └─ 其它组件/类型         专属组件放这里，不要进 ui/
```

**不需要改 `App.vue` 注册视图**：`platform/tools.ts` 用 `import.meta.glob('../tools/*/View.vue')` 在构建时自动收集，`App.vue` 按 id 懒加载。唯一需要改 `App.vue` 的是**新图标**。

## 2. `View.vue` 最小骨架

```vue
<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'

import { callTool } from '../../platform/bridge'
import { t } from '../../platform/i18n'
import { loadSettings, revision } from '../../platform/settings'
import { notifyError } from '../../platform/toast'
import type { ToolDef } from '../../platform/types'
import DataTable from '../../ui/DataTable.vue'

const props = defineProps<{ tool: ToolDef }>()

const a = ref<number | string>(2)
const b = ref<number | string>(3)
const op = ref('add')
const rows = ref<Record<string, any>[]>([])
const busy = ref(false)

const OP_OPTIONS = ['add', 'sub', 'mul', 'div']

async function evaluate() {
  busy.value = true
  try {
    const data = await callTool<{ result: number; expression: string }>(
      props.tool.id,
      'evaluate',
      { a: Number(a.value), b: Number(b.value), op: op.value },
    )
    rows.value = [{ ...data }]
  } catch (error) {
    notifyError(error)
  } finally {
    busy.value = false
  }
}

onMounted(async () => {
  try {
    await loadSettings(props.tool.id)
  } catch (error) {
    notifyError(error)
  }
})

// 设置抽屉保存后 revision 会 +1；需要按设置重算/重取图时监听它
watch(
  () => revision[props.tool.id],
  () => {
    void evaluate()
  },
)
</script>

<template>
  <div class="workbench">
    <section class="panel">
      <div class="panel-head">{{ t('calc.panel.input') }}</div>
      <div class="panel-body">
        <div class="field-row">
          <div class="field">
            <label class="field-label">{{ t('calc.field.a') }}</label>
            <input v-model.number="a" class="input mono" type="number" />
          </div>
          <div class="field">
            <label class="field-label">{{ t('calc.field.b') }}</label>
            <input v-model.number="b" class="input mono" type="number" />
          </div>
        </div>

        <div class="field">
          <label class="field-label">{{ t('calc.field.op') }}</label>
          <select v-model="op" class="input">
            <option v-for="item in OP_OPTIONS" :key="item" :value="item">
              {{ t(`calc.op.${item}`) }}
            </option>
          </select>
        </div>

        <div class="actions">
          <button class="btn primary" :disabled="busy" @click="evaluate">
            {{ t('calc.action.evaluate') }}
          </button>
        </div>
      </div>
    </section>

    <section class="panel">
      <div class="panel-head">{{ t('calc.panel.history') }}</div>
      <div class="result-body">
        <DataTable :columns="tool.columns" :rows="rows" :selected="null" />
      </div>
    </section>
  </div>
</template>

<style scoped>
.workbench {
  height: 100%;
  display: grid;
  grid-template-columns: 360px minmax(0, 1fr);
  gap: 14px;
  min-height: 0;
}

.actions {
  display: flex;
  gap: 8px;
  margin-top: 4px;
}

.result-body {
  flex: 1;
  min-height: 0;
  overflow: hidden;
}
</style>
```

## 3. 约定

- **工具 id 从 `props.tool.id` 取**，不要写死字符串；否则复制到别的工具会串。
- **列定义用 `tool.columns`**（来自后端 manifest），不要在前端再抄一份。
- `callTool` 返回的已经是 `data`；失败抛 `BridgeError`，用 `notifyError(error)` 显示。
- 设置通过 `loadSettings(id)` 读缓存；`revision[id]` 变化说明设置被保存/重置，适合触发重算。
- 样式复用 `web/src/styles/base.css`（由 `main.ts` 引入，`tokens.css` 提供主题变量）里的 `.panel`、`.panel-head`、`.panel-body`、`.field`、`.field-row`、`.field-label`、`.input`、`.btn`、`.mono`；主题切换会自动生效。
- 需要键盘快捷键时看 `App.vue` 现有 `Ctrl+1..5` 的实现；不要把工具快捷键写进工具组件。
- 纯前端临时状态（最近种子、折叠状态）可以用 `localStorage`，但**用户偏好应进 settings**。

## 4. i18n：三份 JSON

目录 `web/src/tools/<id>/i18n/`，文件名即语言代码：`zh_CN.json`、`zh_TW.json`、`en.json`。`platform/i18n.ts` 会先合并外壳 `web/src/i18n/*.json`，再合并工具词典，所以 `unit.pcs` / `unit.perArray` / `unit.slotsPerBox` 这类通用词条直接复用外壳，不必在工具里重复。工具自己的键必须覆盖：

- `manifest.name_key` / `description_key`
- 每个 `manifest.actions[].labelKey`
- 每个 `manifest.columns[].nameKey`
- 每个 `Group.label`、`Field.label`
- 每个 enum `options[].label`
- `Field.unit` 如果含 `.`（会被当作 i18n key）
- 页面上用到的面板标题、按钮、提示、空态等

示例（`zh_CN.json`）：

```json
{
  "calc.name": "数学计算器",
  "calc.description": "两个数加、减、乘、除",
  "calc.panel.input": "输入",
  "calc.panel.history": "历史记录",
  "calc.field.a": "第一个数",
  "calc.field.b": "第二个数",
  "calc.field.op": "运算符",
  "calc.field.decimals": "保留小数位",
  "calc.settings.basic": "基础",
  "calc.op.add": "加",
  "calc.op.sub": "减",
  "calc.op.mul": "乘",
  "calc.op.div": "除",
  "calc.action.evaluate": "计算",
  "calc.col.expression": "算式",
  "calc.col.result": "结果"
}
```

缺键时 `t()` 会回退到 `zh_CN` 再回退到 key 本身，所以漏翻不会崩，但界面会出现原始 key。

## 5. 图标

在 `web/src/App.vue` 的 `ICONS` 表里加一项，值是 24×24 viewBox 内的 SVG 片段（无 `<svg>` 外层）：

```ts
const ICONS: Record<string, string> = {
  // ...
  calc: '<rect x="4" y="4" width="16" height="16" rx="3" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M8 8h8M8 12h3M8 16h3M14 12v4" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>',
}
```

`manifest.icon` 必须与键名一致；未登记的图标会静默回退 `spark`。

## 6. 调用文件 / 剪贴板（平台能力）

工具不要自己弹文件对话框，统一走 `invoke`：

```ts
import { invoke } from '../../platform/bridge'

const picked = await invoke<{ cancelled?: boolean; name: string; text: string }>('file_open_text')
if (!picked.cancelled) {
  const result = await callTool(props.tool.id, 'convert', { text: picked.text })
}

// 导出：默认写到数据目录 output/，bom=true 方便 Excel
await invoke('file_save_text', `${props.tool.id}_export.csv`, csv, '', true)

// 剪贴板
await invoke('clipboard_write', text)
```

对应后端签名见 `api.py`：`file_open_text()`、`file_open_texts()`、`file_save_text(filename, content, directory="", bom=True)`、`clipboard_write(text)`。

## 7. 长任务 UI

若动作是 `*_start / *_status / *_stop`（如 `slime`）：

- 点开始后拿到 `taskId`，用 `setInterval` 轮询 `*_status`（200–500ms）；
- 进度条绑定 `sent/total` 或 `progress`；
- 离开工具/组件卸载时清理定时器，但**不要**自动 stop 任务（切回来要能接回）；
- 取消按钮调 `*_stop`，不要直接丢弃 `taskId`。

参考 `web/src/tools/slime/View.vue` 的扫描轮询与 `web/src/tools/puppet/View.vue` 的执行日志。

## 8. 构建与产物

```powershell
cd web
npm run build
```

- `web/dist` 是入库产物，应用直接服务这个目录；不 build 前端改动不会生效。
- 开发调试可用 `python main.py --dev --debug`（Vite + devtools），但提交前仍要 `npm run build`。
- 构建后回仓库根看 `git status`：应只多出 `web/dist` 下的变化与你的源码/词条文件。
