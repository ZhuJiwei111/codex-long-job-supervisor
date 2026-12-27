# Codex 长任务监督插件

[English](README.md) · [运行示例](examples/README.md) · [MIT 许可证](LICENSE)

运行本机或 SSH 远端命令时，让 Codex 等到任务结束、阶段变化或健康告警再处理。独立的 Python 进程负责采样和保存事件，等待期间无需模型反复查询日志。

## 安装

需要支持 `codex plugin` 的 Codex CLI，客户端环境能找到 Python 3.9 以上版本的 `python3`。无需安装第三方 Python 包。

```sh
codex plugin marketplace add ZhuJiwei111/codex-long-job-supervisor
codex plugin add long-job-supervisor@long-job-tools
```

新开一个 Codex 会话，在可信项目中试用下面的提示词。

> 使用 $supervise-long-jobs 做一次短测试。在当前目录让 Python 等待 5 秒后打印 42。等到完成事件后，检查日志并确认事件。

也可把第一条命令中的仓库名换成本地克隆目录的绝对路径。如果解释器不叫 `python3`，先在本地 [MCP 配置](plugins/long-job-supervisor/.mcp.json) 把 command 改成解释器绝对路径，再从本地安装。

## 整晚按额度调度 Codex CLI

从仓库获取[额度调度示例](examples/README.md#quota-aware-batch)。在可信 Git 工作目录里准备好每个任务的提示词文件，先预览。

```sh
python3 examples/quota.py --rate 2 --maximum 4 --reserve 10
```

这里假设每个 CLI 每小时消耗 2 个百分点，最多同时运行 4 个，预留 10 个百分点。根据你的实际用量调整。预览只查询额度。添加 `--run` 和文件路径才会启动消耗额度的只读任务。示例每分钟重新计算可派发数量，额度不足时暂停，到首次重置时间停止派发，等待已启动的任务结束。额度反馈有延迟，预留量无法硬性保证。

## 运行与恢复

- [技能](plugins/long-job-supervisor/skills/supervise-long-jobs/SKILL.md)负责选择命令和[监控条件](plugins/long-job-supervisor/skills/supervise-long-jobs/references/observation-contracts.md)。可选磁盘空间、心跳文件和 Linux NVIDIA 进程监控。远端部署见 [SSH 配置](plugins/long-job-supervisor/skills/supervise-long-jobs/references/remote-access.md)。
- 执行主机需要持续运行。关闭客户端后，重新连接时可用 `list_jobs` 和 `inspect_job` 查看未确认事件。处理后调用 `ack_event`。中断等待不会终止命令。
- 插件不会重开已关闭的会话或自动重试。命令退出码不能证明产物正确。仅观察外部进程时，原进程退出码未知。
- 只运行可信命令。避免在参数和输出中包含凭据。保护默认状态目录 `~/.local/state/long-job-supervisor`，或给 CLI 和 MCP 同时指定相同的 `PLJS_STATE_ROOT`。
