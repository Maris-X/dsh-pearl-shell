# DSH 鲸鱼悬浮球插件（dsh-whale-ball）

为 [DeepSeek Harness](https://github.com/deepseek-ai) 写的独立悬浮球插件。
从 `@yunxii/dsh-client-ui-skin-maid-whale-webui` 拆出，只要它的**进程提示音 + 进度显示**，
外加网页悬浮球、桌面悬浮球 exe、DSH 设置页开关。

## 三个半边

| 半边 | 文件 | 生效方式 |
| --- | --- | --- |
| 宿主侧 | `index.js` | 拷到已安装目录后**重启 DSH** |
| 网页侧 | `client.js` | 拷过去后刷新页面（有 HMR，约 15 秒自动重载） |
| 桌面球 | `desktop-pet/*.py` → 打包 exe | `python -m PyInstaller pet.spec --noconfirm`（onedir） |

## 目录

```
whale-ball/
├── index.js              宿主侧：状态归约、配置读写、/state 与 /config 路由
├── client.js             客户端：网页内悬浮球 + 提示音 + 设置页标签
├── package.json          插件清单
├── cordis.patch.yml      补丁层
├── desktop-pet/          桌面版独立程序（Python + PySide6）
├── 修复日志/              每次修 bug 的记录（症状→根因→修法→验证）
├── 运行日志/              运行基线快照
├── 待修复BUG/             BUG 清单
└── CONTINUE-HERE.md      接续说明（新对话先读这个）
```

## 状态机

`IDLE / THINKING / WORKING / WAITING / SUCCESS / ERROR / DISCONNECTED`

- 状态灯：空闲/完成=常亮绿，进行中=闪烁蓝，等待确认=快闪橙，出错=常亮红
- 择优权重 `activePriority`：`WAITING 60 > WORKING 50 > THINKING 40 > ERROR 30 > SUCCESS 20`
- 终态余温 `activeWindowMs`（默认 5 分钟）：超过窗口回 IDLE 静息

## 测试

```powershell
& 'E:\DeepseekHarness\resources\runtime\primary-runtime\dependencies\node\bin\node.exe' `
  'test-bug004.mjs'
```

> ⚠️ 宿主依赖（`@deepseek-ai/*`）只在已安装目录能解析；
> 测试脚本会把源码临时拷到 `.asar-tmp\dsh\` 旁边再 import。

## 部署

改完源码 → 拷到 `E:\DSH\profiles\desktop\node_modules\dsh-whale-ball\` → 重启 DSH。
详细排查记录见桌面 `AI\鲸鱼悬浮球插件-问题排查记录.md`。
