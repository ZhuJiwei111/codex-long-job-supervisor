# Codex 长任务监督插件

[English](README.md) · [运行示例](examples/README.md) · [MIT 许可证](LICENSE)

运行本机或 SSH 远端命令时，让 Codex 等到任务结束、阶段变化或健康告警再处理。独立的 Python 进程负责采样和保存事件，等待期间无需模型反复查询日志。

## 安装

需要支持 `codex plugin` 的 Codex CLI，客户端环境能找到 `python3`（Python 3.9 或更高版本）。无需安装第三方 Python 包。

```sh
codex plugin marketplace add ZhuJiwei111/codex-long-job-supervisor
codex plugin add long-job-supervisor@long-job-tools
```

新开一个 Codex 会话，在可信项目中试用下面的提示词。

> 使用 $supervise-long-jobs 做一次短测试。在当前目录让 Python 等待 5 秒后打印 42。等到完成事件后，检查日志中是否有 42，并确认事件。

也可把第一条命令中的仓库名换成本地克隆目录的绝对路径。如果解释器不叫 `python3`，先在本地 [MCP 配置](plugins/long-job-supervisor/.mcp.json) 把 command 改成解释器绝对路径，再从本地安装。

## 适用场景

| 任务 | Codex 可以等待的事件 |
| --- | --- |
| 编译构建、文件下载 | 命令成功、失败，或磁盘空间不足 |
| 数据处理 | 流水线主动报告阶段变化，或心跳文件长时间未更新 |
| 模型训练 | 在支持进程监控的 Linux 主机上，目标进程树的 NVIDIA GPU 利用率持续偏低 |
| 多组并行评测 | 通过 `wait_any` 等待多个已登记任务中的下一条事件 |

## 工作原理

[技能](plugins/long-job-supervisor/skills/supervise-long-jobs/SKILL.md)在执行主机上启动独立的监督进程，也可以只读观察已有进程。事件保存在执行主机上，客户端断线后可以重新接续。

```text
Codex ── CLI ──▶ 监督进程 ──▶ 任务命令
  │                │
  │                ▼
  └── MCP 等待 ◀── 事件记录
```

1. **运行**。监督进程记录进程身份，收集自己启动的命令的输出，并以原子方式写入退出结果。远端部署见 [SSH 配置](plugins/long-job-supervisor/skills/supervise-long-jobs/references/remote-access.md)。
2. **等待**。MCP 服务通过 `wait_event` 或 `wait_any` 等待事件，期间无需模型反复查询。要在运行中接收告警或阶段变化，可配置[监控条件和阶段快照](plugins/long-job-supervisor/skills/supervise-long-jobs/references/observation-contracts.md)。
3. **接续**。断线重连后，用 `list_jobs` 和 `inspect_job` 查找未确认事件。核对当前状态和产物后，逐条调用 `ack_event` 确认。中断等待不会终止命令。

## 使用边界

- 执行主机需要持续运行。插件不会重开已关闭的会话或自动重试失败的命令。收到告警后，由使用者决定如何处理。
- 选择会等待全部工作完成的命令。若启动器提交任务后立即退出，退出码只反映启动器自身的结果。只读观察已有进程时，无法获取原进程的退出码。任务产物需要单独验证。
- 只使用可信命令和主机。监督进程继承启动者的权限。避免在参数和输出中包含凭据，妥善保管连接配置和默认目录 `~/.local/state/long-job-supervisor` 中的日志。要更换状态目录，请给 CLI 和 MCP 服务设置相同的 `PLJS_STATE_ROOT`。

## 在仓库根目录运行测试

```sh
python3 -m unittest discover -s plugins/long-job-supervisor/tests
```
