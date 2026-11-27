#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""LSP_PlayerKit 新工具接线自检（skill: lspkit-add-tool）。

用法（在仓库根执行）：
    .\.venv\Scripts\python.exe .dsh\skills\lspkit-add-tool\scripts\check_tool.py <tool-id>
    .\.venv\Scripts\python.exe .dsh\skills\lspkit-add-tool\scripts\check_tool.py <tool-id> --strict

检查内容：
- 后端工具目录与六个文件、MANIFEST 声明、动作/处理器对应、schema 默认值；
- 三语 i18n 覆盖 manifest 与 schema 用到的键；
- App.vue 图标、View.vue；
- tools/__init__.py 注册、tests 的两个登记点；
- 工具互不 import、core 无 IO；
- web/dist 是否比 web/src 旧。

退出码：0 = 无 FAIL（有 WARN 也算通过）；1 = 有 FAIL；2 = 用法/路径错误。
依赖：仅标准库，Python 3.9。
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
LANGS = ("zh_CN", "zh_TW", "en")
AREA_ORDER = ("后端", "前端", "测试与登记", "规范")

SEV_PASS = "PASS"
SEV_WARN = "WARN"
SEV_FAIL = "FAIL"


class Report:
    """收集并按区域输出检查结果。"""

    def __init__(self) -> None:
        self.items: list[tuple[str, str, str]] = []

    def add(self, severity: str, area: str, message: str) -> None:
        self.items.append((severity, area, message))

    def ok(self, area: str, message: str) -> None:
        self.add(SEV_PASS, area, message)

    def warn(self, area: str, message: str) -> None:
        self.add(SEV_WARN, area, message)

    def fail(self, area: str, message: str) -> None:
        self.add(SEV_FAIL, area, message)

    def counts(self) -> tuple[int, int, int]:
        pass_n = sum(1 for sev, _, _ in self.items if sev == SEV_PASS)
        warn_n = sum(1 for sev, _, _ in self.items if sev == SEV_WARN)
        fail_n = sum(1 for sev, _, _ in self.items if sev == SEV_FAIL)
        return pass_n, warn_n, fail_n

    def emit(self, tool_id: str, repo: Path) -> int:
        pass_n, warn_n, fail_n = self.counts()
        print("工具接线自检")
        print("  工具 id：{}".format(tool_id))
        print("  仓库根：{}".format(repo))
        for area in AREA_ORDER:
            rows = [(sev, msg) for sev, a, msg in self.items if a == area]
            if not rows:
                continue
            print("\n[{}]".format(area))
            for sev, msg in rows:
                print("  {:<4} {}".format(sev, msg))
        extra = [item for item in self.items if item[1] not in AREA_ORDER]
        if extra:
            print("\n[其它]")
            for sev, _area, msg in extra:
                print("  {:<4} {}".format(sev, msg))
        print("\n结果：{} passed / {} warn / {} fail".format(pass_n, warn_n, fail_n))
        if fail_n:
            print("结论：未通过。先修 FAIL，再跑 pytest 与 npm run build。")
            return 1
        if warn_n:
            print("结论：通过（有 WARN，请逐条确认是否可接受）。")
        else:
            print("结论：通过。")
        return 0


# --------------------------------------------------------------------------- #
# 定位与解析
# --------------------------------------------------------------------------- #
def locate_repo(explicit: str | None) -> Path:
    if explicit:
        root = Path(explicit).resolve()
        if not (root / "src" / "lspkit" / "tools").is_dir():
            raise SystemExit("不是仓库根（缺 src/lspkit/tools）：{}".format(root))
        return root
    here = Path(__file__).resolve()
    for parent in [here] + list(here.parents):
        if (parent / "src" / "lspkit" / "tools" / "__init__.py").is_file():
            return parent
    raise SystemExit("找不到仓库根，请用 --repo 指定")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def parse_ast(path: Path, report: Report | None = None, area: str = "后端") -> ast.Module | None:
    try:
        return ast.parse(read_text(path), filename=str(path))
    except SyntaxError as exc:
        if report is not None:
            report.fail(area, "{} 语法错误：{}".format(path.name, exc))
        return None


def const_str(node: ast.AST | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def call_keyword(call: ast.Call, name: str) -> ast.AST | None:
    for keyword in call.keywords:
        if keyword.arg == name:
            return keyword.value
    return None


def parse_manifest(path: Path) -> dict | None:
    tree = parse_ast(path)
    if tree is None:
        return None
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        if not any(isinstance(t, ast.Name) and t.id == "MANIFEST" for t in node.targets):
            continue
        call = node.value
        if not isinstance(call, ast.Call):
            return None
        info: dict = {
            "id": const_str(call_keyword(call, "id")),
            "name_key": const_str(call_keyword(call, "name_key")),
            "description_key": const_str(call_keyword(call, "description_key")),
            "icon": const_str(call_keyword(call, "icon")),
            "order": None,
            "version": const_str(call_keyword(call, "version")),
            "actions": [],
            "columns": [],
        }
        order_node = call_keyword(call, "order")
        if isinstance(order_node, ast.Constant) and isinstance(order_node.value, int):
            info["order"] = order_node.value

        actions_node = call_keyword(call, "actions")
        if isinstance(actions_node, ast.List):
            for element in actions_node.elts:
                if not isinstance(element, ast.Dict):
                    continue
                entry = {}
                for key_node, value_node in zip(element.keys, element.values):
                    key = const_str(key_node)
                    if key:
                        entry[key] = const_str(value_node)
                info["actions"].append(entry)

        columns_node = call_keyword(call, "columns")
        if isinstance(columns_node, ast.List):
            for element in columns_node.elts:
                if not isinstance(element, ast.Dict):
                    continue
                entry = {}
                for key_node, value_node in zip(element.keys, element.values):
                    key = const_str(key_node)
                    if key:
                        value = const_str(value_node)
                        if value is None and isinstance(value_node, ast.Constant):
                            value = value_node.value
                        entry[key] = value
                info["columns"].append(entry)
        return info
    return None


def parse_handlers(path: Path) -> list[str]:
    tree = parse_ast(path)
    if tree is None:
        return []
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        if any(isinstance(t, ast.Name) and t.id == "HANDLERS" for t in node.targets):
            if isinstance(node.value, ast.Dict):
                return [s for s in (const_str(k) for k in node.value.keys) if s]
    return []


def parse_schema(path: Path) -> tuple[list[str], list[dict]]:
    tree = parse_ast(path)
    if tree is None:
        return [], []
    group_labels: list[str] = []
    fields: list[dict] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.id if isinstance(func, ast.Name) else None
        if name == "Group" and len(node.args) >= 2:
            label = const_str(node.args[1])
            if label:
                group_labels.append(label)
        elif name == "Field" and len(node.args) >= 2:
            key = const_str(node.args[0])
            label = const_str(node.args[1])
            default_node = node.args[3] if len(node.args) > 3 else call_keyword(node, "default")
            uses_defaults_dict = (
                isinstance(default_node, ast.Subscript)
                and isinstance(default_node.value, ast.Name)
                and default_node.value.id in ("D", "DEFAULT_SETTINGS")
            )
            unit = const_str(call_keyword(node, "unit"))
            options = call_keyword(node, "options")
            option_labels: list[str] = []
            if isinstance(options, ast.List):
                for element in options.elts:
                    if not isinstance(element, ast.Dict):
                        continue
                    label_node = None
                    for key_node, value_node in zip(element.keys, element.values):
                        if const_str(key_node) == "label":
                            label_node = value_node
                    text = const_str(label_node)
                    if text:
                        option_labels.append(text)
            if key:
                fields.append(
                    {
                        "key": key,
                        "label": label or "",
                        "unit": unit or "",
                        "option_labels": option_labels,
                        "uses_defaults_dict": uses_defaults_dict,
                    }
                )
    return group_labels, fields


def collect_dict_paths(node: ast.AST, prefix: str = "", out: set[str] | None = None) -> set[str]:
    """收集 DEFAULT_SETTINGS 里的点号路径；值可以是变量，只关心键。"""

    if out is None:
        out = set()
    if not isinstance(node, ast.Dict):
        return out
    for key_node, value_node in zip(node.keys, node.values):
        key = const_str(key_node)
        if not key:
            continue
        path = prefix + key
        out.add(path)
        if isinstance(value_node, ast.Dict):
            collect_dict_paths(value_node, path + ".", out)
    return out


def parse_defaults_keys(path: Path) -> set[str]:
    tree = parse_ast(path)
    if tree is None:
        return set()
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        if any(isinstance(t, ast.Name) and t.id == "DEFAULT_SETTINGS" for t in node.targets):
            return collect_dict_paths(node.value)
    return set()


def imported_tool_ids(path: Path) -> list[str]:
    tree = parse_ast(path)
    if tree is None:
        return []
    ids: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 1 and node.module is None:
            for alias in node.names:
                if alias.name not in ids:
                    ids.append(alias.name)
    return ids


def parse_app_icon_keys(app_vue: Path) -> set[str]:
    text = read_text(app_vue)
    match = re.search(r"const ICONS[^=]*=\s*\{(.*?)\n\}", text, re.S)
    if not match:
        return set()
    return set(re.findall(r"^\s{2}([A-Za-z0-9_]+):", match.group(1), re.M))


# --------------------------------------------------------------------------- #
# 检查
# --------------------------------------------------------------------------- #
def check_backend(repo: Path, tool_id: str, report: Report) -> dict | None:
    backend = repo / "src" / "lspkit" / "tools" / tool_id
    required = [
        "__init__.py",
        "manifest.py",
        "actions.py",
        "schema.py",
        "defaults.py",
    ]
    if not ID_RE.match(tool_id):
        report.fail(
            "后端",
            "id '{}' 不是合法 Python 包名（只允许小写字母开头、a-z0-9_，不能含 '-'）".format(tool_id),
        )
    else:
        report.ok("后端", "id 是合法包名")

    if not backend.is_dir():
        report.fail("后端", "目录不存在：src/lspkit/tools/{}".format(tool_id))
        return None
    report.ok("后端", "目录存在：src/lspkit/tools/{}".format(tool_id))

    for name in required:
        if (backend / name).is_file():
            report.ok("后端", "文件存在：{}".format(name))
        else:
            report.fail("后端", "缺少文件：{}".format(name))

    if (backend / "legacy.py").is_file():
        report.ok("后端", "文件存在：legacy.py")
    else:
        legacy_text = ""
        for candidate in ("manifest.py", "__init__.py"):
            path = backend / candidate
            if path.is_file():
                legacy_text += read_text(path)
        if re.search(r"\bLEGACY\s*=\s*None\b", legacy_text):
            report.ok("后端", "无 legacy.py，LEGACY = None（无历史格式）")
        else:
            report.fail("后端", "缺少 legacy.py，且没有声明 LEGACY = None")

    manifest = parse_manifest(backend / "manifest.py") if (backend / "manifest.py").is_file() else None
    if manifest is None:
        report.fail("后端", "manifest.py 里找不到 MANIFEST = ToolManifest(...)")
        return None

    if manifest["id"] == tool_id:
        report.ok("后端", "MANIFEST.id 与目录名一致")
    else:
        report.fail(
            "后端",
            "MANIFEST.id='{}' 与目录 '{}' 不一致".format(manifest["id"], tool_id),
        )

    version = manifest["version"] or ""
    if SEMVER_RE.match(version):
        report.ok("后端", "version 形如 x.y.z：{}".format(version))
    else:
        report.warn("后端", "version 不像 x.y.z：{!r}".format(version))

    if manifest["order"] is None:
        report.fail("后端", "MANIFEST.order 缺失或不是整数")
    else:
        report.ok("后端", "order = {}".format(manifest["order"]))

    if not manifest["icon"]:
        report.fail("后端", "MANIFEST.icon 缺失")
    if not manifest["name_key"] or not manifest["description_key"]:
        report.fail("后端", "name_key / description_key 缺失")

    for label, key in (("name_key", manifest["name_key"]), ("description_key", manifest["description_key"])):
        if key and not key.startswith(tool_id + "."):
            report.warn("后端", "{} '{}' 未以 '{}.' 开头".format(label, key, tool_id))

    action_ids = [a.get("id") for a in manifest["actions"] if a.get("id")]
    if not action_ids:
        report.warn("后端", "MANIFEST.actions 为空（如果前端不显示按钮可忽略）")
    for entry in manifest["actions"]:
        action_id = entry.get("id")
        label_key = entry.get("labelKey")
        if action_id and not label_key:
            report.warn("后端", "动作 '{}' 缺 labelKey".format(action_id))
        if label_key and not label_key.startswith(tool_id + "."):
            report.warn("后端", "动作 '{}' 的 labelKey 未以 '{}.' 开头".format(action_id, tool_id))

    handlers = parse_handlers(backend / "manifest.py") if (backend / "manifest.py").is_file() else []
    missing_handlers = [a for a in action_ids if a not in handlers]
    if missing_handlers:
        report.fail("后端", "actions 中的动作没有对应 HANDLERS：{}".format(", ".join(missing_handlers)))
    else:
        report.ok("后端", "actions 与 HANDLERS 一一对应")
    unused = [h for h in handlers if h not in action_ids]
    if unused:
        sample = ", ".join(unused[:3])
        more = " 等 {} 个".format(len(unused)) if len(unused) > 3 else ""
        report.warn("后端", "HANDLERS 有未在 actions 暴露的动作（通常有意）：{}{}".format(sample, more))

    columns = manifest["columns"]
    if not columns:
        report.warn("后端", "MANIFEST.columns 为空（结果表没有列）")
    for column in columns:
        if not column.get("key") or not column.get("nameKey"):
            report.fail("后端", "列定义缺 key/nameKey：{}".format(column))
        elif not str(column.get("nameKey")).startswith(tool_id + "."):
            report.warn("后端", "列 '{}' 的 nameKey 未以 '{}.' 开头".format(column.get("key"), tool_id))

    groups, fields = parse_schema(backend / "schema.py") if (backend / "schema.py").is_file() else ([], [])
    default_keys = parse_defaults_keys(backend / "defaults.py") if (backend / "defaults.py").is_file() else set()
    referenced_defaults = [f["key"] for f in fields if f.get("uses_defaults_dict")]
    missing_defaults = [key for key in referenced_defaults if key not in default_keys]
    if missing_defaults:
        report.fail(
            "后端",
            "schema.py 用 D[...] 引用了默认值，但 defaults.py 缺：{}".format(", ".join(missing_defaults)),
        )
    elif referenced_defaults:
        report.ok("后端", "schema 的 {} 个 D[...] 默认值都能在 defaults.py 找到".format(len(referenced_defaults)))
    elif fields:
        report.ok("后端", "schema 默认值均为内联，无需 defaults.py 提供键")
    for field in fields:
        if field["label"] and not field["label"].startswith(tool_id + "."):
            report.warn("后端", "字段 '{}' 的 label 未以 '{}.' 开头".format(field["key"], tool_id))

    # __init__.py 导出
    init_path = backend / "__init__.py"
    if init_path.is_file():
        text = read_text(init_path)
        missing = [name for name in ("MANIFEST", "HANDLERS", "LEGACY") if name not in text]
        if missing:
            report.fail("后端", "__init__.py 未导出：{}".format(", ".join(missing)))
        else:
            report.ok("后端", "__init__.py 导出 MANIFEST / HANDLERS / LEGACY")

    # 注册
    registry_path = repo / "src" / "lspkit" / "tools" / "__init__.py"
    if registry_path.is_file():
        tree = parse_ast(registry_path)
        registered = False
        imported = tool_id in imported_tool_ids(registry_path)
        if tree is not None:
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                func = node.func
                if not isinstance(func, ast.Attribute) or func.attr != "register":
                    continue
                if not isinstance(func.value, ast.Name) or func.value.id != "registry":
                    continue
                if not node.args:
                    continue
                first = node.args[0]
                if (
                    isinstance(first, ast.Attribute)
                    and first.attr == "MANIFEST"
                    and isinstance(first.value, ast.Name)
                    and first.value.id == tool_id
                ):
                    registered = True
        if imported:
            report.ok("后端", "已从 tools/__init__.py import")
        else:
            report.fail("后端", "未在 tools/__init__.py 中 import '{}'".format(tool_id))
        if registered:
            report.ok("后端", "已 registry.register")
        else:
            report.fail("后端", "未在 tools/__init__.py 中 registry.register({}.MANIFEST, ...)".format(tool_id))

    return {
        "manifest": manifest,
        "fields": fields,
        "groups": groups,
        "action_ids": action_ids,
    }


def check_frontend(repo: Path, tool_id: str, manifest: dict | None, schema_info: dict, report: Report) -> None:
    web_dir = repo / "web" / "src" / "tools" / tool_id
    if web_dir.is_dir():
        report.ok("前端", "目录存在：web/src/tools/{}".format(tool_id))
    else:
        report.fail("前端", "目录不存在：web/src/tools/{}".format(tool_id))

    if not web_dir.is_dir():
        return

    # 收集该工具前端的全部源码文本：动作/列可能写在子组件里，不只 View.vue
    texts: list[str] = []
    for path in web_dir.rglob("*"):
        if path.is_file() and path.suffix in (".vue", ".ts"):
            try:
                texts.append(read_text(path))
            except OSError:
                continue
    joined = "\n".join(texts)

    view = web_dir / "View.vue"
    if not view.is_file():
        report.fail("前端", "缺少 web/src/tools/{}/View.vue".format(tool_id))
    else:
        report.ok("前端", "View.vue 存在")
        if not re.search(r"\b(?:callTool|invoke)\s*[<(]", joined):
            report.warn("前端", "工具目录里没有任何 callTool/invoke 调用")
        if "defineProps" not in joined:
            report.warn("前端", "View.vue 没有 defineProps（拿不到 props.tool）")

    # manifest 的 actions/columns 只有在 View 真正消费时才必须是可渲染文案
    uses_actions = "tool.actions" in joined
    uses_columns = "tool.columns" in joined

    base_keys: list[str] = []
    action_keys: list[str] = []
    column_keys: list[str] = []
    if manifest:
        for key in (manifest.get("name_key"), manifest.get("description_key")):
            if key:
                base_keys.append(key)
        for entry in manifest.get("actions", []):
            if entry.get("labelKey"):
                action_keys.append(entry["labelKey"])
        for column in manifest.get("columns", []):
            if column.get("nameKey"):
                column_keys.append(str(column["nameKey"]))
    for label in schema_info.get("groups", []):
        if label:
            base_keys.append(label)
    for field in schema_info.get("fields", []):
        if field.get("label"):
            base_keys.append(field["label"])
        unit = field.get("unit") or ""
        if unit and "." in unit:
            base_keys.append(unit)
        for label in field.get("option_labels", []):
            base_keys.append(label)

    def unique(keys: list[str]) -> list[str]:
        out: list[str] = []
        for key in keys:
            if key not in out:
                out.append(key)
        return out

    base_keys = unique(base_keys)
    action_keys = unique(action_keys)
    column_keys = unique(column_keys)

    i18n_dir = web_dir / "i18n"
    if not i18n_dir.is_dir():
        report.fail("前端", "缺少 i18n 目录")

    # 合并顺序与 platform/i18n.ts 一致：外壳词典 → 工具词典
    shell_dir = repo / "web" / "src" / "i18n"
    merged: dict[str, dict] = {}
    for lang in LANGS:
        messages: dict = {}
        for base in (shell_dir, i18n_dir):
            path = base / "{}.json".format(lang)
            if not path.is_file():
                continue
            try:
                data = json.loads(read_text(path))
            except json.JSONDecodeError as exc:
                report.fail("前端", "{} 不是合法 JSON：{}".format(path.name, exc))
                continue
            if isinstance(data, dict):
                messages.update(data)
        merged[lang] = messages

    for lang in LANGS:
        if not (i18n_dir / "{}.json".format(lang)).is_file():
            report.fail("前端", "缺少 web/src/tools/{}/i18n/{}.json".format(tool_id, lang))

    def check_group(category: str, keys: list[str], blocking: bool) -> None:
        if not keys:
            return
        missing_cn = [k for k in keys if k not in merged["zh_CN"]]
        if missing_cn:
            level = report.fail if blocking else report.warn
            hint = "" if blocking else "（前端未消费 manifest 的该部分，可暂缓）"
            level(
                "前端",
                "{} zh_CN 缺 {} 个{}：{}".format(category, len(missing_cn), hint, ", ".join(missing_cn[:8])),
            )
        else:
            report.ok("前端", "{} zh_CN 齐全（{} 个键）".format(category, len(keys)))
        for lang in ("zh_TW", "en"):
            missing = [k for k in keys if k not in merged[lang]]
            if missing:
                report.warn(
                    "前端",
                    "{} {} 缺 {} 个（会回退简体）：{}".format(category, lang, len(missing), ", ".join(missing[:8])),
                )

    check_group("基础文案", base_keys, True)
    check_group("动作文案", action_keys, uses_actions)
    check_group("列表文案", column_keys, uses_columns)

    app_vue = repo / "web" / "src" / "App.vue"
    if manifest and manifest.get("icon") and app_vue.is_file():
        icons = parse_app_icon_keys(app_vue)
        if manifest["icon"] in icons:
            report.ok("前端", "图标 '{}' 已在 App.vue 登记".format(manifest["icon"]))
        else:
            report.fail("前端", "图标 '{}' 不在 App.vue 的 ICONS 里".format(manifest["icon"]))

    # web/dist 新鲜度
    src_dir = repo / "web" / "src"
    dist_index = repo / "web" / "dist" / "index.html"
    if src_dir.is_dir():
        latest = max((p.stat().st_mtime for p in src_dir.rglob("*") if p.is_file()), default=0)
        if not dist_index.is_file():
            report.warn("前端", "web/dist/index.html 不存在，需要 npm run build")
        elif dist_index.stat().st_mtime < latest:
            report.warn("前端", "web/dist 比 web/src 旧，记得 cd web; npm run build")
        else:
            report.ok("前端", "web/dist 不旧于 web/src")


def check_tests(repo: Path, tool_id: str, report: Report) -> None:
    boundaries = repo / "tests" / "test_boundaries.py"
    if boundaries.is_file():
        text = read_text(boundaries)
        match = re.search(r"TOOL_IDS\s*=\s*\((.*?)\)", text, re.S)
        listed = re.findall(r"['\"]([^'\"]+)['\"]", match.group(1)) if match else []
        if tool_id in listed:
            report.ok("测试与登记", "已在 test_boundaries.TOOL_IDS 中")
        else:
            report.fail("测试与登记", "未加入 tests/test_boundaries.py 的 TOOL_IDS")
    else:
        report.fail("测试与登记", "缺少 tests/test_boundaries.py")

    bridge = repo / "tests" / "test_bridge.py"
    if not bridge.is_file():
        report.fail("测试与登记", "缺少 tests/test_bridge.py")
        return
    text = read_text(bridge)
    match = re.search(r"assert\s+ids\s*==\s*\[(.*?)\]", text, re.S)
    expected = re.findall(r"['\"]([^'\"]+)['\"]", match.group(1)) if match else []
    if tool_id in expected:
        report.ok("测试与登记", "已在 test_app_state_lists_tools 的期望列表")
    else:
        report.fail("测试与登记", "未加入 test_app_state_lists_tools 的 assert ids == [...]")

    # 顺序：按各工具 manifest.order 计算
    registry = repo / "src" / "lspkit" / "tools" / "__init__.py"
    if expected and registry.is_file():
        orders: dict[str, int] = {}
        for name in imported_tool_ids(registry):
            manifest_path = repo / "src" / "lspkit" / "tools" / name / "manifest.py"
            if not manifest_path.is_file():
                continue
            info = parse_manifest(manifest_path)
            if info is not None and info["order"] is not None:
                orders[name] = info["order"]
        want = [name for name in sorted(orders, key=lambda n: orders[n])]
        if want and set(want) == set(expected):
            if want != expected:
                report.fail(
                    "测试与登记",
                    "期望列表顺序应为 {}（按 manifest.order），当前是 {}".format(want, expected),
                )
            else:
                report.ok("测试与登记", "工具清单顺序与 manifest.order 一致")

    contract = False
    tests_dir = repo / "tests"
    for path in tests_dir.rglob("*.py"):
        try:
            content = read_text(path)
        except OSError:
            continue
        if re.search(r"tool_call\(\s*[\"']{0}[\"']".format(re.escape(tool_id)), content):
            contract = True
            break
    if contract:
        report.ok("测试与登记", "存在 tool_call('{}', ...) 契约测试".format(tool_id))
    else:
        report.warn("测试与登记", "没有找到 tool_call('{}', ...) 的契约测试".format(tool_id))


def check_rules(repo: Path, tool_id: str, report: Report) -> None:
    tools_dir = repo / "src" / "lspkit" / "tools"
    backend = tools_dir / tool_id
    others = [
        p.name
        for p in tools_dir.iterdir()
        if p.is_dir() and p.name not in (tool_id, "_template", "__pycache__")
    ]
    if not backend.is_dir():
        return

    cross_hits: list[str] = []
    core_hits: list[str] = []
    for path in sorted(backend.rglob("*.py")):
        tree = parse_ast(path)
        if tree is None:
            continue
        rel = path.relative_to(backend)
        in_core = rel.parts and rel.parts[0] == "core"
        for node in ast.walk(tree):
            modules: list[str] = []
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level == 0 and node.module:
                    modules = [node.module]
                elif node.level > 0 and node.module:
                    modules = [node.module]
            for module in modules:
                for other in others:
                    if (
                        module == "lspkit.tools.{}".format(other)
                        or module.startswith("lspkit.tools.{}.".format(other))
                        or module == "tools.{}".format(other)
                        or module.startswith("tools.{}.".format(other))
                        or (isinstance(node, ast.ImportFrom) and node.level > 0 and module == other)
                    ):
                        cross_hits.append("{} -> {}".format(rel, module))
                if in_core:
                    if module == "lspkit.platform" or module.startswith("lspkit.platform."):
                        core_hits.append("{} -> {}".format(rel, module))
                    if module in ("os", "pathlib", "json"):
                        core_hits.append("{} -> {}".format(rel, module))

    if cross_hits:
        report.fail("规范", "工具之间出现横向 import：{}".format("; ".join(cross_hits[:6])))
    else:
        report.ok("规范", "没有 import 其他工具")

    if core_hits:
        report.fail("规范", "core/ 访问了平台层或 IO：{}".format("; ".join(core_hits[:6])))
    else:
        report.ok("规范", "core/ 保持纯函数")


def force_utf8() -> None:
    """让 Windows 控制台/管道按 UTF-8 输出，避免中文变成乱码。"""

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass


def main(argv: list[str]) -> int:
    force_utf8()
    parser = argparse.ArgumentParser(description="LSP_PlayerKit 新工具接线自检")
    parser.add_argument("tool_id", help="工具 id，例如 calc")
    parser.add_argument("--repo", default=None, help="仓库根（默认向上查找 src/lspkit/tools）")
    parser.add_argument("--strict", action="store_true", help="把 WARN 也视为失败")
    args = parser.parse_args(argv)

    repo = locate_repo(args.repo)
    tool_id = args.tool_id.strip()
    report = Report()

    backend_info = check_backend(repo, tool_id, report)
    manifest = backend_info["manifest"] if backend_info else None
    check_frontend(repo, tool_id, manifest, backend_info or {}, report)
    check_tests(repo, tool_id, report)
    check_rules(repo, tool_id, report)

    code = report.emit(tool_id, repo)
    if code == 0 and args.strict and report.counts()[1] > 0:
        print("--strict：WARN 视为失败。")
        return 1
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
