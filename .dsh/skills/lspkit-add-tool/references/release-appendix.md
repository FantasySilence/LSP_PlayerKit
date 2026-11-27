# 发布附录（可选）

只在要发版时执行。日常开发只需要 Step 1–4（见主 SKILL）。

## 1. 版本号：5 个文件、6 处

| 文件 | 位置 |
|---|---|
| `resources/version.json` | `"version": "x.y.z"` |
| `src/lspkit/__init__.py` | `__version__ = "x.y.z"` |
| `pyproject.toml` | `version = "x.y.z"` |
| `web/package.json` | `"version": "x.y.z"` |
| `web/package-lock.json` | 顶层 `"version"` 与 `packages[""].version` 两处 |

改完用 grep 确认没有漏网：

```powershell
Select-String -Path resources\version.json,src\lspkit\__init__.py,pyproject.toml,web\package.json,web\package-lock.json -Pattern '1\.3\.'
```

## 2. README 与截图

- `README.md`（中文）与 `docs/README.en.md`（英文）都要加：工具章节（功能、用法、设置）、截图引用。
- 截图目录：`README_img/`（中）与 `README_img/en/`（英），编号连续。当前到 `20-slime-probe.png`，新图从 21 开始。
- 截图规格参考现有：主界面 1857×990 左右、浅色/深色按章节统一；设置抽屉 1500×1102。
- 新工具的描述、按钮、表格、提示都要有中英（以及 `zh_TW`）词条，截图里不要出现原始 key。

## 3. 重新生成 PDF

生成脚本已从仓库删除，只剩 `docs\__pycache__\build_readme_pdf.cpython-39.pyc`。绕行：

```powershell
Copy-Item docs\__pycache__\build_readme_pdf.cpython-39.pyc docs\build_readme_pdf.pyc
.\.venv\Scripts\python.exe docs\build_readme_pdf.pyc --lang both
Remove-Item docs\build_readme_pdf.pyc
```

产物覆盖 `resources/docs/README.pdf` 与 `README.en.pdf`。脚本按 `__file__` 定位仓库根，必须放在 `docs\` 下执行。

> 以后若长期维护，建议重写一个「README.md → 打印用 HTML → Edge headless `--print-to-pdf`」的小脚本，替换这个 `.pyc`。

## 4. 前端构建（打包前必做）

```powershell
cd web
npm run build
cd ..
```

`web/dist` 是入库产物；打包会把 `web/dist` 与 `resources/` 一起带进 exe 目录。

## 5. PyInstaller 打包

spec 只在本地 `packaging/`，**不入库**：

```powershell
.\.venv\Scripts\python.exe -m PyInstaller packaging\LSP_PlayerKit.spec --noconfirm
.\.venv\Scripts\python.exe -m PyInstaller packaging\ConfigGenerator.spec --noconfirm
.\.venv\Scripts\python.exe -m PyInstaller packaging\MainCannonConfigMaker.spec --noconfirm
.\.venv\Scripts\python.exe -m PyInstaller packaging\BorderCannonConfigMaker.spec --noconfirm
.\.venv\Scripts\python.exe -m PyInstaller packaging\StationConfigMaker.spec --noconfirm
```

主程序产物 `dist/LSP_PlayerKit/`；四个附赠工具 exe 产出在 `dist/`，按需复制进 `dist/LSP_PlayerKit/`。

打包后冒烟：

1. 双击 `dist\LSP_PlayerKit\LSP_PlayerKit.exe`，窗口正常起；
2. 左轨工具数量正确（当前 5 个业务工具 + 敬请期待 + 关于）；
3. 新工具能出结果；
4. `data\` 自动生成；
5. 版本徽章与 `resources/version.json` 一致。

压缩与校验：

```powershell
Compress-Archive -Path dist\LSP_PlayerKit -DestinationPath dist\LSP_PlayerKit-vX.Y.Z-win64.zip
Get-FileHash dist\LSP_PlayerKit-vX.Y.Z-win64.zip -Algorithm SHA256
```

## 6. 提交、tag、Release

```powershell
git status --short
git diff --stat
# 按路径显式 add，不要 git add -A
git add README.md docs/README.en.md README_img README_img/en resources/docs resources/version.json src web tests
git commit -m "feat: 新增 <tool> 工具"
git tag -a vX.Y.Z -m "LSP PlayerKit vX.Y.Z"
git push origin master
git push origin vX.Y.Z
```

- 提交前确认没有 `build/`、`dist/`、`data/`、`packaging/`、`__pycache__/`。
- GitHub Release 的 tag 要指向**最终收尾提交**（含版本号/关于截图/PDF），否则 Release 树的 README 与 PDF 会落后一条——见 `HANDOFF.md` §10 的 v1.3.1 案例。
- Release 正文写：新增功能、修复、升级注意、已知限制、安装方式（网盘链接/提取码）。当前所有 Release 都没有 zip 附件，只给网盘；若想直链下载可手动上传 zip。
- 上传网盘后，人工打开分享页确认文件已替换。

## 7. 本地交接文档

`HANDOFF.md`、`TODO.md` 只留本地（`.gitignore` 忽略），发版后更新：

- HEAD / tag / 版本号 / 测试数 / 产物大小与 SHA256；
- 新增工具与改动摘要；
- 未完成事项与已知问题。

## 8. 发布检查单

- [ ] 版本号 5 文件 6 处一致
- [ ] README 中英都补了工具章节与截图
- [ ] `npm run build` 已跑，`web/dist` 已更新
- [ ] PDF 已重新生成（两份）
- [ ] 测试全绿（`pytest tests`，不加 `-q`）
- [ ] exe 冒烟通过，版本徽章正确
- [ ] zip 已生成并记录 SHA256
- [ ] 提交、打 tag、推送
- [ ] GitHub Release 正文与目标 commit 正确
- [ ] 网盘已上传并人工确认
- [ ] `HANDOFF.md` / `TODO.md` 已更新
