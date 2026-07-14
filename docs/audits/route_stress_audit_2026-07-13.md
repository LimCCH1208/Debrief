# debrief 大型项目路由压力审计（2026-07-13）

> 2026-07-15 closure: Build 817 replaced the queued knowledge-page entrance callbacks and per-route opacity animations with coalesced, reusable runtime objects. The same 1500-switch no-wait scenario now settles with zero route timers, zero page animations, and zero stale knowledge-page focus calls. See `build_817_route_accessibility_2026-07-15/README.md`.

## 测试对象

- 项目：真实 `quant-New-project-2` 隔离数据库副本
- 项目体积：约 203GB
- 代码证据：8469 处
- 页面：项目记忆、课程闯关、代码证据、概念账本、复盘轨迹
- 环境：Qt offscreen、减少动态效果、无外部模型请求

## 极限切换诊断

第一次测试不等待任何 UI 计时器，连续完成 1500 次页面切换。峰值 RSS 从 227.1MB 增至 345.3MB，Python 当前分配从 10.3MB 增至 19.9MB。

这不是正常用户速度：概念账本每次进入会排入一个 80ms 入场回调，而测试在回调触发前继续切页，故意制造了尚未到期的回调队列。该结果用于暴露极端连点成本，不能作为常规内存泄漏结论。

## 真实速度压力测试

每次切页等待 90ms，让页面入场回调和事件循环完成；连续执行 100 轮、共 500 次页面切换。

| 轮次 | 峰值 RSS | Python 当前分配 | Python 峰值分配 |
| ---: | ---: | ---: | ---: |
| 20 | 267.7MB | 16.6MB | 23.5MB |
| 40 | 267.7MB | 16.6MB | 23.5MB |
| 60 | 267.7MB | 16.6MB | 23.5MB |
| 80 | 267.7MB | 16.6MB | 23.5MB |
| 100 | 267.7MB | 16.6MB | 23.5MB |

总耗时约 66.8 秒。所有切换都验证了导航 key 与目标页面一致，没有路由错乱、异常或退出。内存在前 20 轮完成 Qt 页面缓存后保持平台值，不呈线性增长。

## 结论与边界

- 真实交互速度下没有观察到持续内存泄漏。
- Build 817 之前，极端无等待连点会暂时堆积入场回调；该风险现已由可取消、可合并的单实例计时器关闭。
- 本测试覆盖高频路由和大型项目加载；后续 `mac_workflow_worker_soak_4h_2026-07-14.json` 已补齐四小时本地模型、Qt worker 与页面轮转门禁。真实供应商网络抖动、限流和付费请求仍属于凭据边界外的独立验收。
