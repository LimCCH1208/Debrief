# Build 877 GitHub arm64 runner 迁移审计

## 缺口

Build 876 的 CI 与正式发布 workflow 仍固定在 `macos-14`。GitHub 官方
`actions/runner-images` 清单在 2026 年 7 月已经将 `macos-15` 列为当前标准 arm64
镜像，并宣布 macOS 14 镜像进入弃用周期。继续依赖旧标签会让可持续发布能力随着
runner 下线失效。

官方依据：

- https://github.com/actions/runner-images#available-images
- https://github.com/actions/runner-images/releases

## 实现

- PR / main / 手动 CI 与手动签名发布统一迁到 `macos-15`。
- 两条 workflow 都在安装依赖、读取发布凭据和构建之前验证 `uname -m` 为 `arm64`。
- 同时读取 `sysctl.proc_translated`，拒绝经 Rosetta 运行的宿主，避免把转译构建误标成
  原生 Apple Silicon 产物。
- 发布测试固定检查新 runner、架构预检以及旧 `macos-14` 标签不会返回。

## 验证

- macOS 发布专项：`30 passed`。
- 全量测试：`620 passed`。
- QA DMG：`dist/qa/debrief-0.1.0-877-arm64-local-qa.dmg`。
- SHA-256：`121609f1d8d04d46ebc4a37dc8e74de149fd1bf6fa54f3154c73e346f021215d`。
- arm64、ad-hoc 签名、DMG CRC、挂载启动、隔离覆盖安装、二次启动和数据库保留均通过。
- 练习 Seatbelt、完整课程闯关、五页面产品链路和统一实时模型链路均从冻结 App 通过。
- `/Applications/debrief.app` 已原子更新到 Build 877；普通启动和上述四条门禁再次通过。
- `installed-native-crash-gate.json` 证明安装验收区间没有新增 `.ips/.crash`。
- Qt 6.10 会在首次初始化 `QFontDatabase.SystemFont.FixedFont` 时报告一次缺失的通用
  `Monospace` 别名；空 Qt 应用可独立复现，属于非致命上游提示，不将其误报为产品崩溃。

## 外部边界

当前仓库仍没有 Git remote，因此只能证明 workflow 配置与本地对应门禁一致，不能伪造
GitHub-hosted `macos-15` 的首次运行记录。配置远端后，第一次托管运行及 artifact 上传仍是
正式完成证据的一部分。

## 界面边界

本轮没有修改产品 UI；Build 876 已验收的课程地图、错题修复和关卡结算设计保持不变。
