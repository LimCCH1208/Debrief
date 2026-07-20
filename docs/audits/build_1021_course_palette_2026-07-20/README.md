# Build 1021 course palette acceptance

## 结论

用户提供的截图拍摄于 2026-07-19 10:04，其中课程地图仍使用大面积高饱和蓝色底场和亮蓝主按钮。当前源码与安装版已经完成后续收敛，不再呈现该问题：

- 路线背景改为石墨黑，取消大面积蓝色铺底；
- 章节信号改为低饱和灰青，只保留在节点、细线和状态标签中；
- 当前关卡按钮改为暗底细描边，不再使用纯亮蓝填充；
- 页面仍保留冷色识别，但不再依赖高饱和色建立层级。

## 实机证据

- 应用：`/Applications/debrief.app`
- 构建：Build 1017，包含课程色彩收敛提交
- 项目：`quant-New-project-2`
- 路由：课程闯关 -> 课程地图
- 截图：`01-installed-course-route.jpeg`
- 截图尺寸：1159 x 768
- SHA-256：`16f01e8c06419291dceddd1c85dae560fc5b22ba828fc64304b5774ecddfc370`

实机通过 macOS Accessibility 点击进入课程闯关，再从等待模型的关卡页返回课程地图。课程地图正常显示 13 关，当前关卡按钮可访问，应用未退出。

## 验证

```text
40 passed in 5.09s
```

测试命令：

```bash
.venv/bin/python -m pytest tests/test_curriculum_view.py -q
```

当前工作树还使用 `tools/render_ui_scenes.py` 重新生成了确定性课程场景，与实机的低饱和色彩方向一致。该渲染输出保存在 `/tmp/debrief-build1021-course-palette/`，未纳入仓库。

## 修改边界

本轮没有继续改动 UI 源码。截图中的问题已由以下现有提交处理：

- `9b7b5ef` Mute the course quest color system
- `bb9d679` Refine the course route palette
- `395b374` Mute the course route accent
- `906f570` Clarify the course action anchor

继续叠加颜色修改会重新增加噪声，因此本轮只补充当前安装版验收证据。
