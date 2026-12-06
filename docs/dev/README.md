# 开发笔记（普通用户不用看）

这里放的是开发过程中的工作文档，内容偏「作者自己的机器」：里边的路径、端口、提交号都是当时的快照，
换台机器照抄跑不起来，看个思路就行。

| 文件 | 是什么 |
|---|---|
| `CONTINUE-HERE.md` | 一轮开发结束时的交接笔记：架构、待办、踩过的坑 |
| `VERIFY-REPORT.md` | 某次全量验收的检查项与结论 |
| `PROVENANCE.md` | 各部分代码的来源、许可与改写范围 |
| `host-harness.mjs` | 宿主侧离线测试：用真 cordis + 假 webServer 直接加载 `index.js` |
| `test-bug004.mjs` / `test-client.cjs` | 早期针对具体 BUG 的回归脚本 |

产品文档在仓库根目录：[README](../README.md) · [INSTALL](../INSTALL.md) · [CHANGELOG](../CHANGELOG.md)。
