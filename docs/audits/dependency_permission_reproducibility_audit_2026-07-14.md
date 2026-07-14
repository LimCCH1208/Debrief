# debrief 依赖、权限与沙箱复现审计（2026-07-14）

## 结论

日常开发、测试、离屏 UI 验证和本地 QA 打包不需要管理员权限，也不应读取真实
用户配置。项目现在用 `uv.lock` 固定 Darwin arm64 的完整依赖解析，开发、CI 和
Mac 构建统一执行 `uv sync --frozen --group dev`。

Codex 宿主沙箱、debrief 应用的数据读取边界和学员练习的 Seatbelt 沙箱是三层
不同权限。项目不能自行绕过宿主审批；“自己审”落实为缩小命令作用域、把缓存和
测试数据放进仓库或 `/tmp`，以及只在真实外部授权边界前停止。

## 本轮收紧

- 新增 `uv.lock`，CI 固定使用 `uv 0.11.24`，不再按范围临时解析依赖。
- 构建缓存固定到 `build/uv-cache` 与 `build/pyinstaller-cache`，smoke 数据固定到
  `build/smoke-data`；QA 镜像数据固定到 `build/qa-dmg-smoke`。
- 构建与 QA 脚本禁止依赖 `sudo`、真实 `$HOME` 或写死的 `/Users/...` 路径，并由
  自动化测试守住该边界。
- LiteLLM 默认使用锁定依赖中附带的本地模型价格表，避免首次模型调用和
  PyInstaller 分析阶段产生无提示的价格表联网请求。
- Mac soak 的资源基线改为主页面至少完整轮转一次后采样；异常报告保留完整
  Python 调用栈，不再把冷启动页面初始化误报为资源泄漏。

## 允许自动执行

- 仓库与 `/tmp` 内的读取、修改、测试、构建和隔离 QA 数据写入。
- 固定入口 `uv lock`、`uv sync` 和 `scripts/package-mac-qa.sh`。首次解析或下载
  依赖需要网络；后续 frozen sync、测试和已准备环境中的构建不需要额外授权。
- 离屏 Qt 行为测试、ad-hoc 签名校验、DMG 创建、只读挂载与镜像内 smoke。

## 必须保留的外部授权边界

- Developer ID 证书、Keychain 首次访问、Apple 公证提交和 Gatekeeper 正式验收。
- 真实模型 API Key、付费请求，以及把用户项目内容发送给所选模型服务商。
- 控制其他 GUI App、读取受保护目录、结束非本任务进程、删除数据或重写 Git 历史。

## 复现证据

- 当前工作区：`483 passed`。
- `/tmp/debrief-lock-smoke-20260714` 独立 Git 副本：frozen sync、`483 passed`、
  PyInstaller 构建和 App 离屏启动均通过。
- `uv.lock` SHA-256：
  `6e1964ffdfda18b835a1973e193a29aeddc0c9b506b18620c5aeac684698f030`。
- build 782：arm64、bundle id `ai.debrief.app`、ad-hoc 签名严格校验通过。
- QA DMG：`dist/qa/debrief-0.1.0-782-arm64-local-qa.dmg`；CRC、只读挂载、镜像内
  启动和 `0700`/`0600` 数据权限检查通过。
- DMG SHA-256：
  `c2cd90ed060bb5fea34b94653d97cfa7f93c270c5c706a4a17fc2e681d17061e`。

PyInstaller 仍会提示 LiteLLM 的可选 Proxy UI 缺少 `fastapi`；debrief 只使用
LiteLLM 客户端路由，不打包或启动 Proxy UI，因此这不是运行时缺失，也不应为了
消除提示引入无关服务端依赖。
