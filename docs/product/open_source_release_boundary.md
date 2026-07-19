# debrief 开源发布边界

更新日期：2026-07-18

## 已落地

- Python/PySide6 主程序使用 Windows、macOS、Linux 通用依赖锁。
- `debrief` GUI entry point 可通过 `uv run debrief` 启动。
- GitHub Actions 三平台矩阵运行核心测试、PyInstaller 构建和冻结包内产品冒烟。
- 三平台冻结包通过回环模型服务验证模型发现、SSE 课程生成、判题重试、修复题与重启恢复。
- VS Code Stable、Insiders、VSCodium 项目历史按三平台标准目录聚合。
- Linux 有明确的中文字体和等宽字体回退，不再错误依赖微软雅黑。
- Linux 练习使用 Bubblewrap 隔离文件、网络和进程；缺少 `bwrap` 时失败关闭。
- Windows 冻结包使用无网络 capability 的 AppContainer 私有 profile 运行自包含练习 worker。
- macOS 保留更严格的 Seatbelt 练习沙箱、原生崩溃和签名门禁。
- macOS 真实状态兼容门禁会以 immutable 模式读取源库、显式复制用户状态、系统级断网、禁用钥匙串，并比较源库与
  副本运行前后的 SQLite 逻辑指纹；它不会把真实用户数据库纳入仓库或发布包。
- Agent 品牌图标不再提交或打入安装包；运行时只读取本机应用图标，缺失时使用自有像素标题。
- 公开源码门禁会拒绝敏感运行数据、密钥形态、开发者绝对路径、超大文件和未审查品牌素材。
- 远程模型外发需要绑定到精确服务地址的显式确认；切换端点会撤销确认，全部模型消息统一脱敏。
- `public-source.toml` 把完整内部视觉审计留在工程仓库，公开快照由脚本生成独立 Git 仓库。
- `Public source release` 手动工作流严格拒绝缺少许可证、脏快照和来源提交不一致；
  它还会在独立公开仓库中重跑完整跨平台产品测试、冻结构建与产品冒烟，
  只在全部通过后生成源码 tarball、Git bundle、清单与 SHA-256。

## 当前发布阻塞

| 阻塞 | 当前证据 | 公开发布前动作 |
| --- | --- | --- |
| 代码许可证未选择 | 仓库没有 `LICENSE` | 项目所有者选择 SPDX 许可证后再添加，不由实现者代替作法律决定 |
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
2. 安装包与源码清单不包含未审查的第三方素材；
3. GitHub 三平台 CI 对目标提交全部绿色；
4. 新用户按 README 从空环境完成 frozen sync、启动、导入项目和首关课程；
5. 仓库不包含密钥、真实 Agent 会话、真实项目代码或用户数据库。

正式公开源码 artifact 只能由 `.github/workflows/public-source-release.yml` 生成；
三平台日常 CI 中允许缺少许可证的 public-source job 只用于技术审计，不能作为发布
授权或公开发布完成证据。
