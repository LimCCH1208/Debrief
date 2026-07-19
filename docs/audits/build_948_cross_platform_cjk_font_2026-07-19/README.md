# Build 948 跨平台中文字体打包验收

## 缺口

此前源码模式可以从仓库 `assets/fonts` 注册像素字体，但冻结应用仍沿用用户数据目录寻找字体。
Windows 和 Linux 如果没有安装中文系统字体，主界面会回退到不可控字体，甚至出现方框或字重错乱。

## 修复

- 冻结应用从 PyInstaller 的只读资源目录注册随包字体，源码模式继续读取仓库资源。
- macOS 优先使用 PingFang SC；Windows 优先使用 Microsoft YaHei UI；Linux 优先使用随包的 Noto Sans CJK SC。
- 所有平台都随包携带 Noto Sans CJK SC 作为中文正文兜底，并保留 Ark Pixel 作为克制使用的像素标题字体。
- 跨平台冻结包验证会真实启动应用，读取字体报告，并拒绝未加载 Noto 或选中不可读中文字体的产物。

Noto Sans CJK SC 来自官方 `notofonts/noto-cjk` 仓库，固定上游提交
`f8d157532fbfaeda587e826d4cd5b21a49186f7c`，采用 SIL Open Font License 1.1。

## 干净公开仓库验证

从提交 `0186ee6c09af949d588d1359301c38cee9ec544f` 重新导出独立公开仓库：

- 公开仓库根提交：`5c31a65e80f92841de1d689d9cafc0064d57d54b`
- 公开文件：240 个，22,166,036 bytes
- 最大文件：`assets/fonts/NotoSansCJKsc-Regular.otf`，16,437,364 bytes
- 字体 SHA-256：`2c76254f6fc379fddfce0a7e84fb5385bb135d3e399294f6eeb6680d0365b74b`
- 技术公开门禁：通过，零违规
- 锁定依赖：77 个包
- 主仓库完整测试：`775 passed in 21.59s`
- 独立公开仓库完整测试：`775 passed in 43.37s`
- PyInstaller macOS arm64 Build 948：通过
- 冻结应用跨平台契约验证：通过
- 公开 Git 工作树：洁净

## 冻结应用字体证据

Build 948 冻结应用在隔离 HOME 和应用数据目录中启动并正常退出，报告：

```json
{
  "platform": "darwin",
  "selected_family": "PingFang SC",
  "bundled_families": [
    "Noto Sans CJK SC",
    "Ark Pixel 16px Prop zh_cn"
  ]
}
```

`.app` 内 Noto 字体与源码字体的 SHA-256 完全一致。冻结包验证同时通过原生凭证存储启动、
练习沙箱、课程闯关、五栏目产品流程和本地模型流程。

## 边界

本机只能生成 macOS arm64 原生产物。Windows 与 Linux 的字体选择和冻结路径已有单元测试及
同一验证脚本约束，但仍须在 GitHub hosted runner 上产生各自的原生可执行文件。正式开源发布
仍待项目所有者选择 SPDX `LICENSE`；macOS 对外分发仍待 Developer ID 与 Apple 公证。
