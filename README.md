熵源连续输出的值越来越像，健康检测一次都没报警，密钥就这样用低熵材料生成出来了：本仓库实现熵源健康检测与密钥生成准入控制，公开接口共八个函数。

一、契约

必须做重复计数与频率检测。连续相同值必须累计并触发告警。熵估计低于阈值必须标记不可用。降级时必须阻塞密钥生成。恢复后必须重新累计。批量检测各源独立。

二、不变量

连续重复超过上限必然触发告警。不可用状态下的生成请求一律拒绝。

三、公开接口

feed
repetition_count
estimate_entropy
check_threshold
mark_unusable
allow_generation
validate_state
health_batch

四、本地测试

在仓库根目录运行 python -m pytest tests -q

## 字段表

| 字段 | 取值 |
| --- | --- |
| 所属领域 | 安全 |
| 子方向 | 漏洞检测与攻防 |
| 任务类型 | Bugfix |
| 语言/框架 | Python 3, pytest |
| 环境可复现等级 | 无外部依赖 |

