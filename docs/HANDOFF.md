# MotUI 3 Signal Lab Demo 恢复交接文档（历史记录）

> 当前 Demo 已重做为 LIFE ENGINE。本文仅保留 Signal Lab 的历史交接信息，不再描述当前实现。

更新日期：2026-12-12
分支：`refactor/motui-3`
当前 HEAD：`3d1f550 demo: redesign four Signal Lab themes`
当前状态：**九场景 Demo 已完成恢复，并完成表格/控件视觉恢复、terminal-native 内核主题简化与四套 Demo 主题重构。**

> 本文保留为历史完成记录，并已随 LIFE ENGINE 重构一并提交。

---

## 1. 交付结果

外部 `motui-demo==3.0.0` 已恢复为九场景 Signal Lab：

```text
splash, menu, components, layout, motion, dashboard, terminal, themes, gallery
```

已恢复的主要行为：

- 内核 `Theme()` / `DEFAULT_THEME` 为 terminal-native 中性默认：透明背景、继承终端前景、属性状态与少量 ANSI 强调色。
- Demo 四套产品主题：Signal / Cyan（不透明深色）、Aurora / Violet（不透明深色）、Paper / Blueprint（不透明浅色）、Mono / Phosphor（透明终端绿）。
- Splash 5×7 像素字标、86 颗星、连续 effect acts、remix 排队与边界生效。
- Home 六实验索引、实时 miniature 预览、数字键/方向键/Tab/Enter/鼠标启动。
- Components 真实控件、实时代码、Table 排序、Toast、Dialog 和页面焦点。
- Layout 四个 constraint drill、split/dock、双轴滚动、TextArea 与宽表横滚。
- Pulse braille rhythm game、判定窗口、score/combo、暂停与重置。
- Dashboard 60Hz 剧情、4Hz 采样、relay 切换、干扰/恢复和暂停不跳时。
- X-Ray 输入到单元格管线、能力色阶、marker ladder、键盘/鼠标报告 feed。
- Skin Lab 真实控件、四主题 compare、全局主题切换。
- Gallery Tree/Table/Markdown/Input/Slider/ProgressBar 与旧版部分重置语义。
- F1 field manual、F2 calm、`c-t` 主题、`c-p` 命令面板、状态栏和 60Hz phase。
- 10 tick 的确定性 `slice` / `scan` 场景转场。
- 100×30、80×24、120×40 三种尺寸适配。

## 2. 本轮提交

| 提交 | 内容 |
| --- | --- |
| `fbc83be` | 九场景 shell、registry、CLI、五主题、60Hz 运行时 |
| `ed54ce1` | Menu/Components/Layout/Dashboard/Themes/Gallery 静态场景与交互 |
| `471cb8b` | Splash/Motion/Terminal 动画与输入场景 |
| `ff11362` | Home miniature、主题 compare 打磨、确定性转场 |
| `5d9c4e8` | 九场景 semantic goldens、README、安装 smoke 与 terminal 渲染优化 |
| `19d6bc0` | TableView 完整网格、自然宽高、padding 与 Table 便捷构造器 |
| `ccb5597` | terminal-native 主题 API 简化、Panel/Row/控件样式恢复与渲染性能优化 |
| `3d1f550` | 四套 Demo 主题、状态栏/背景/控件应用修复与 semantic goldens |

此前内核与组件提交保持不变：

```text
a09adc7 docs: record restored defaults and complete public contracts
f53adbd feat: complete component and optional content matrix
ff6d205 feat: complete editing layout and scrolling primitives
579d25d fix: harden MotUI 3 core runtime and interaction
```

## 3. 当前工作区

```text
## refactor/motui-3
?? docs/HANDOFF.md
```

- 所有代码、测试、快照和文档修改均已提交。
- 没有 push。
- 旧版基线临时提取目录已清理。
- `dist/` 与 `demo/dist/` 为构建产物，不纳入提交。

## 4. 验证基线

| 检查 | 结果 |
| --- | --- |
| Core 测试 | `287 passed` |
| Demo 测试 | `22 passed` |
| Ruff | `All checks passed` |
| Pyright | `0 errors, 0 warnings` |
| import-linter | `9 kept, 0 broken` |
| API snapshot | `537 names match` |
| Semantic goldens | `9 scenes match` |
| Frame budgets | 全部通过；scene p95 `3.63 ms / 4 ms`，dashboard `5.57 ms / 8 ms` |
| Table scroll | `0.72 ms/notch` |
| Overlay | `0.75 ms p95 / 2 ms` |
| `uv build` | 通过 |
| `uv build --project demo` | 通过 |
| 安装 smoke | 临时环境安装 wheel 后，9 个场景全部渲染通过 |
| 尺寸矩阵 | 4 主题 × 9 场景 × 3 尺寸，共 108 帧有界且确定 |

## 5. 关键实现文件

### Demo

- [demo/src/motui_demo/showcase.py](../demo/src/motui_demo/showcase.py)：Shell、焦点、帮助、状态栏、转场。
- [demo/src/motui_demo/registry.py](../demo/src/motui_demo/registry.py)：九场景唯一注册表。
- [demo/src/motui_demo/scene.py](../demo/src/motui_demo/scene.py)：`SceneHost` 产品服务契约。
- [demo/src/motui_demo/palettes.py](../demo/src/motui_demo/palettes.py)：四套 Demo 产品主题与 pixel palette。
- [demo/src/motui_demo/minis.py](../demo/src/motui_demo/minis.py)：Home 六个 miniature。
- [demo/src/motui_demo/sections](../demo/src/motui_demo/sections)：九个场景实现。
- [demo/tests/test_demo.py](../demo/tests/test_demo.py)：Shell、静态场景、焦点、重置、主题与转场测试。
- [demo/tests/test_animated.py](../demo/tests/test_animated.py)：Splash/Motion/Terminal 测试。

### 验证

- [tools/semantic.py](../tools/semantic.py)：使用 registry preview phase 录制九场景快照。
- [tools/smoke_demo.py](../tools/smoke_demo.py)：安装 wheel 后逐场景 headless smoke。
- [tests/golden/semantic](../tests/golden/semantic)：九份 semantic golden。
- [demo/README.md](../demo/README.md)：运行方式、场景与按键说明。

## 6. 保留的硬约束

- 未恢复 MotUI 2 公共 API。
- 未在 `src/motui` 添加 2.x 兼容层、别名或 forwarding module。
- Demo 未建立私有 `Widget` / `ScrollPanel` / `PixelCanvas` / decoder / renderer 兼容层。
- 容器不在 `paint()` 中手动调用 `child.paint()`；子节点由 `Renderer.paint_tree()` 递归。
- 焦点由 `FocusManager` / `FocusScope` 管理，场景不手动写 `.focused`。
- 文本宽度使用 `visible_width` / `fit_text` / `cut_line`，未用码点切片代替列宽。
- 可变状态通过 `State.set()` 或新对象显式更新。
- 所有提交保持在 `refactor/motui-3`，未 push。

## 7. 后续验证命令

在仓库根目录：

```bash
uv run pytest -q -p no:cacheprovider
uv run ruff check .
uv run pyright --pythonpath .venv/Scripts/python.exe
uv run lint-imports
uv run python tools/api.py --check
uv run python tools/semantic.py --check
uv run python tools/framebench.py --check-budgets
uv build
uv build --project demo
uv run python tools/smoke_demo.py
```

在 `demo/` 目录：

```bash
uv run pytest -q -p no:cacheprovider
```

## 8. 当前交付状态

- MotUI 3 内核、通用组件和 optional content 保持已完成状态。
- Signal Lab Demo 已恢复旧版视觉与交互风格，并按用户决定重构为 terminal-native 内核默认与四套 Demo 产品主题。
- 九场景测试、semantic 快照、性能预算、构建和安装 smoke 全部通过。
- 本文是唯一未跟踪文件；是否提交由用户决定。
- 没有剩余阻断项。
