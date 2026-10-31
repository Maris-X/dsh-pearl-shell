# 修复日志 · 2026-10-17 深夜：三个症状同一个根因

> 每次修完往 `修复日志/` 里加一条，格式：症状 → 根因 → 修法 → 验证。

---

## 症状

1. DSH 设置界面始终没有「小鲸鱼悬浮球」标签页
2. 右键悬浮球 →「设置…」卡死，不弹窗
3. DSH 正在跑对话，球却一直常亮绿灯（识别不到"进行中"）

---

## 根因（一句话）

**`dshmarket` 自己的禁用清单里记着 `dsh-whale-ball`，每次启动都会把插件入口强制停用。**

### 证据

```powershell
# 禁用清单
Get-Content "E:\DSH\profiles\desktop\.dsh-market\state.json" -Raw
# {"disabled":["dsh-auto-checkpoint","dsh-whale-ball"], ...}   ← 元凶

# 市场日志（M:\dshmarket\log.ndjson）
#   "toggle","detail":"dsh-whale-ball -> off: fiber=true"
#   "boot","detail":"plugin kept off: dsh-whale-ball"
```

### 为什么三个症状都能被它解释

入口被停用 → 插件 fiber 销毁，但**旧版 `index.js` 里有个 `setInterval` 看门狗**
（当初误判「路由被重载摘掉」而加的）。普通定时器**不随 fiber 销毁**，
它一直拿着旧 fiber 的闭包（空 reducer）继续应答 `/state`。

| 症状 | 机制 |
| --- | --- |
| 接口 200 但永远 IDLE | 僵尸看门狗用空 reducer 应答，`log` 恒为 0 |
| 设置页没有标签页 | 入口停用 → 客户端 bundle 不被服务（404） |
| 右键设置卡死 | 独立 bug（见下） |

---

## 修法

### 1. 清掉 market 的禁用记录

`E:\DSH\profiles\desktop\.dsh-market\state.json` 的 `disabled` 数组删掉 `dsh-whale-ball`。

### 2. profile patch 里显式强制启用（防止反弹）

```yaml
# E:\DSH\profiles\desktop\cordis.patch.yml 末尾
- id: whale-ball
  disabled: false          # ← 关键：market 读到会把它从禁用清单摘掉
  name: dsh-whale-ball
  config:
    position: right-bottom
```

验证 market 认账：

```powershell
node --input-type=module -e "
import { readUserPatchState } from 'file:///E:/DSH/profiles/desktop/node_modules/dshmarket/lib/patch.js';
const s = readUserPatchState('E:/DSH/profiles/desktop/cordis.patch.yml');
console.log('whale-ball forced?', s.forced.includes('whale-ball'));
"
# 期望 true
```

### 3. 拆掉错误的「僵尸看门狗」

```js
// ❌ 旧：定时器不随 fiber 销毁
const timer = setInterval(() => { registerRoute(...) }, 1500);

// ✅ 新：挂 ctx.effect，随 fiber 生命周期走
const offState = registerRoute(STATE_ENDPOINT, stateHandler);
disposers.push(offState);
// ... effect 里 for (const off of disposers) off?.()
```

保留 `webServer.match()` 自查，避免重复注册抛 `duplicate exact route`。

### 4. 修右键设置卡死

根因：在 `QMenu.exec()` **刚返回的瞬间**直接开 `QDialog.exec()`，第二个模态循环接在第一个尾巴上；
无边框 + 置顶 + Tool 窗口上，Qt 把鼠标抓取留在菜单里 → 卡死。

```python
# ❌ 旧
def _open_settings(self):
    dlg = SettingsDialog(...)
    dlg.exec()          # 卡死

# ✅ 新：延后到下一轮事件循环 + 非模态
def _open_settings(self):
    QTimer.singleShot(0, self._open_settings_now)

def _open_settings_now(self):
    ...
    dlg.setModal(False)
    dlg.show(); dlg.raise_(); dlg.activateWindow()
```

窗口引用存 `self._settings_dlg`，`finished` 信号清空，重复点击复用同一窗口。

### 5. 加异常日志

exe 是 `console=False`，`print` 打包后**完全看不见** —— 之前查不出卡死原因就是异常被静默吞了。
新增 `_log_exc()`，所有异常写 `pet-error.log`（exe 同目录）。

### 6. 加单实例锁

宿主重载/重试可能把 exe 拉起两次（实测出现过两个球）。
用 Windows 命名互斥量 `Global\DSHWhaleBallSingleton` 挡住，进程退出内核自动释放。

---

## 验证

| 检查 | 方法 | 结果 |
| --- | --- | --- |
| 宿主 reducer | `host-harness.mjs` 模拟 turn/start→turn/end | ✅ THINKING→WORKING→SUCCESS，log 5 条 |
| 客户端标签注册 | `test-client.cjs` 假 react 跑 apply() | ✅ `id=whale-ball, order=60` |
| 设置窗不阻塞 | `test_open_settings.py` 无头 | ✅ 事件循环正常退出 |
| 单实例 | 连开两次 | ✅ 第二个立即退出 |
| market 认账 | `readUserPatchState` | ✅ forced 含 whale-ball |
| bundle 服务 | `/plugins/??dsh-whale-ball/client.js&rev=` | ✅ 200 |
| **重启后实机** | `/state` | ✅ **state=WORKING, log=29** |

---

## 自动化脚本（留在 `desktop-pet/`）

| 脚本 | 作用 |
| --- | --- |
| `host-harness.mjs` | 假宿主真跑 index.js，验证 reducer |
| `test-client.cjs` | 假 react 真跑 client.js，验证标签注册 |
| `test_open_settings.py` | 无头验证右键设置不阻塞 |
| `test_settings_dialog.py` | 无头验证设置窗构造 |
| `verify_live.py [port]` | 线上 /state 全项自检 |
| `check_dsh.py` | 扫描端口 + 验 19 个配置键 |

---

## 教训

1. **「重启就好」说了三次都是错的** —— 差点又归因到「profile 重载」。配置类的病要先看 `dshmarket` 禁用清单。
2. 看到「响应正常但数据不对」的接口，第一反应是**谁在应答它**，而不是数据为什么不对。
3. **为绕过现象而加的定时器/看门狗，会在根因修好后变成新的故障源。**
4. 无控制台 exe 必须有文件日志，否则异常永远看不见。
