# Build 858 模型恢复门禁审计

## 实机发现

Build 857 在 Hermes 课程的“等待模型”恢复路径中，会把上次保存的 provider、API Base 和模型名称带回模型选择页。真实配置没有 API Key 时，“使用这个模型”仍然可点击，用户会返回课程并触发一次必然失败的模型任务。

## 修复

- API Key、API Base 和模型名称三项齐全时才允许提交模型选择。
- API Key 输入变化会实时更新提交状态。
- 即使通过代码直接触发提交，空 API Key 也只显示内联错误，不关闭页面、不弹窗、不启动模型请求。
- 禁用按钮通过辅助功能和 tooltip 明确说明当前缺少 API Key、API Base 或模型。
- 保留上次模型名称，用户可以补回密钥；不擅自清除历史配置或改选 DeepSeek。

## 自动验证

- `python -m compileall -q src tests`
- `QT_QPA_PLATFORM=offscreen python -m pytest tests -q`
- 结果：588 项测试全部通过。

## 安装版验收

- 产物：`dist/qa/debrief-0.1.0-858-arm64-local-qa.dmg`。
- SHA-256：`982915934b6ddfe4dc069be50d7e43321f59dd5b30cd12f4e6300f7c932d6505`。
- 通过 arm64 构建、ad-hoc 签名、DMG CRC、只读镜像启动、复制安装、第二次启动、练习沙箱 smoke 和课程闯关 smoke。
- `/Applications/debrief.app` 已更新为 Build 858；替换前使用 SQLite backup 备份真实数据库，替换后代码签名结构有效。
- 已安装 App 使用真实历史 DeepSeek 路由且 API Key 为空时，提交按钮为禁用态，原生辅助功能说明为“填写 API Key 后可用”。
- 强制点击禁用按钮后页面保持打开，没有启动模型请求。
- 输入未保存的 QA Key 后按钮实时启用，说明变成“保存此模型并返回课程”；清空后立即恢复禁用。最后取消页面，QA Key 未写入配置。

![已安装 Build 858 的模型恢复门禁](01-installed-model-key-gate.jpg)
