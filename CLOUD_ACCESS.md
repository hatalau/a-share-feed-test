# 按需云端刷新协议

1. 仅使用本专用公开仓库。通过已授权GitHub连接创建唯一文件 requests/request-YYYYMMDDTHHMMSSZ.json，正文只含 requested_at（ISO时间）与 purpose: quote_refresh。提交说明不得含持仓、账户、成本或个人财务信息。
2. requests/** 的 push 触发 verify.yml；无后台高频定时器，不依赖本地电脑。记录 create_file 返回的 commit_sha。
3. 从 Actions runs 查询 head_sha 对应的运行，只看它的实际步骤结果；最多等待120秒，间隔约15秒。不因旧运行成功或更新时间改变而算本次成功。
4. 运行结束后读取 data/primary/quotes.json、data/backup/quotes.json 与 data/primary/history.json。必须检查 provenance.GITHUB_SHA 等于本次请求commit_sha，GITHUB_RUN_ID等于对应运行id，否则继续等或报告覆盖故障，不使用旧文件替代。
5. 行情必须6/6，status=fresh_snapshot，价格有效，逐股as_of与当前北京时间之差不超过60秒。age_seconds是采集时的差值，阅读时必须重新计算。超时/午休/停牌/休市可能被保守拒绝，不能据此说无异动。price相同不证明缓存或无交易，仍查时间戳。
6. primary一般为腾讯，backup强制跳过腾讯、首选新浪；两者各留实际source与attempts。历史同源整篮前复权、量统一股、剔除当天K线，核对through及日线数量，勿把不同复权来源拼接。
7. GitHub Actions排队和ChatGPT调度不保证60秒完成；数据过期则降级为带明确时间的历史快照。连续五交易日稳定性与原有定时任务自行执行此协议仍待验收；仅更新任务说明不等于验收成功。
8. 禁止执行交易，禁止引入收费资源，禁止写入其他仓库，禁止伪称小思投递已接通。
