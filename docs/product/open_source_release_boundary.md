# debrief 开源发布边界

更新日期：2026-07-18

## 已落地

- Python/PySide6 主程序使用 Windows、macOS、Linux 通用依赖锁。
- `debrief` GUI entry point 可通过 `uv run debrief` 启动。
- GitHub Actions 三平台矩阵运行核心测试、PyInstaller 构建和冻结包内产品冒烟。
- VS Code Stable、Insiders、VSCodium 项目历史按三平台标准目录聚合。
- Linux 有明确的中文字体和等宽字体回退，不再错误依赖微软雅黑。
- Linux 练习使用 Bubblewrap 隔离文件、网络和进程；缺少 `bwrap` 时失败关闭。
- Windows 冻结包使用无网络 capability 的 AppContainer 私有 profile 运行自包含练习 worker。
- macOS 保留更严格的 Seatbelt 练习沙箱、原生崩溃和签名门禁。

## 当前发布阻塞

| 阻塞 | 当前证据 | 公开发布前动作 |
| --- | --- | --- |
| 代码许可证未选择 | 仓库没有 `LICENSE` | 项目所有者选择 SPDX 许可证后再添加，不由实现者代替作法律决定 |
| Agent 品牌图标来源不完整 | `assets/agents/` 有 32 个 PNG，但缺逐项官方 URL 与条款 | 完成来源清单，或改为运行时下载/中性来源图形 |
| 仓库历史偏大 | `.git` 约 135 MB，`docs/` 约 70 MB，包含大量内部审计 GIF | 公共仓库仅保留精选验收证据；完整审计放 release artifact 或独立归档仓库 |
| Hosted CI 尚无远端结果 | 当前仓库没有 Git remote | 创建公开仓库后首次推送，三平台任务全部绿色才提升支持声明 |
| Windows 沙箱缺 hosted 证据 | AppContainer 实现和冻结包拒绝探针已进入仓库，但本机不是 Windows | 首次 GitHub Windows runner 必须通过安全代码及文件/网络拒绝探针 |
| Linux 沙箱缺 hosted 证据 | Bubblewrap 实现与 CI 安装步骤已进入仓库，但仓库没有 remote | 首次 GitHub Ubuntu runner 必须通过安全代码及文件/网络拒绝探针 |

## 首个公开版本的支持口径

- Windows、macOS、Linux：项目发现、模型连接、代码复盘、课程地图、关卡教学、进度保存。
- macOS：额外支持本地安全练习执行与签名 App 验收。
- Linux：安装 Bubblewrap 后支持本地安全练习；缺少依赖时明确失败关闭。
- Windows：冻结包支持 AppContainer 安全练习；源码模式没有自包含 worker 时明确失败关闭。

## 停止条件

只有以下证据同时存在，才称为“可公开发布”：

1. 根目录存在明确的 SPDX 许可证文件；
2. 第三方素材清单没有 `source pending`；
3. GitHub 三平台 CI 对目标提交全部绿色；
4. 新用户按 README 从空环境完成 frozen sync、启动、导入项目和首关课程；
5. 仓库不包含密钥、真实 Agent 会话、真实项目代码或用户数据库。
