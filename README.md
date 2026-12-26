# 券单助手 · FastAPI HMDP Redis

**本地生活优惠决策与领券后端**　[运行示例](#运行示例) · [交易流程](#交易流程) · [调度实验](#调度实验) · [本地部署](#本地部署)

一桌人消费 150 元，手上两张互斥的券，哪张更省？如果几百人同时看中最后一张券，谁能领到？项目把查询、优惠试算、本人确认与订单落库分开处理。模型可以协助识别意图和定位条款，库存和订单由后端校验。

![券单助手的登录与优惠试算页面](docs/assistant.png)

## 运行示例

在仓库根目录使用 Python 3.11 和 [uv](https://docs.astral.sh/uv/)。首次安装依赖后，示例和单元测试可以在没有 MySQL、Redis 和模型权重的情况下运行。

```bash
uv sync --frozen
uv run --frozen python demo.py
uv run --frozen python -m unittest discover -s tests
```

[示例](demo.py)假设两张现金券均已满足使用条件，且属于同一个互斥组。订单金额 15,000 分，11 号券减 2,000 分，12 号券减 3,000 分。求解器选择 12 号券，应付 **120 元**。金额计算使用整数分。搜索预算耗尽时，可通过 `exact` 和 `gap` 判断是否已证明最优。

## 交易流程

| 场景 | 入口 | 关键行为 |
| --- | --- | --- |
| 优惠试算 | `POST /claim/decision` | 解析人数、距离、金额等条件，核验条款，计算可行组合 |
| 普通领券 | `GET /claim/preview/{vid}` → `POST /claim/confirm` | 预览凭证绑定用户和规则版本，用户确认后才尝试写入 |
| 限时抢券 | `POST /voucher-order/seckill/{vid}` | Redis 预占并写入 Stream，返回受理状态，由消费者异步落库 |
| 查询结果 | `GET /voucher-order/mine` · `GET /claim/mine` | 分别查询本人的秒杀订单和普通领券记录 |

```mermaid
flowchart LR
    A[秒杀请求] --> B[Redis Lua 校验与预占]
    B --> C[Redis Stream]
    C --> D[消费者]
    D --> E[MySQL 事务与唯一约束]
    E --> F[更新状态并确认消息]
    D -->|多次异常| G[死信队列]
    G -->|核对后重放| C
```

- **普通领券**由 [claims.py](app/service/claims.py) 在事务中校验活动、扣库存、写订单和条款快照。并发重复请求由用户与券的唯一约束兜底，冲突后返回已有订单。
- **限时抢券**由 [flash.py](app/service/flash.py) 负责预占、消费、重新接管待处理消息与死信重放。若提交结果暂时不明，先进入待核查状态，避免错误回补。
- **决策和推理**由 [规则引擎](app/service/discounts.py) 与 [条款核验](app/service/offer_policy.py) 决定优惠是否适用。[意图路由](voucher_agent/planner.py) 限制可执行动作，[批处理队列](voucher_agent/decode_queue.py) 管理等待时间和批量上限。

## 调度实验

一次本地混合负载留出实验同时测量 AI 请求正确且按时完成的数量、交易接口平均吞吐。

| 方案 | 正确且按时完成 | 交易吞吐（请求/秒） |
| --- | ---: | ---: |
| 预选人工配置 | 119 / 126 | 70.24 |
| 学习调度配置 | 126 / 126 | 64.83 |

学习配置提高了这组 AI 请求的按时完成数，但交易吞吐下降。因此保留原默认网关，将[新调度器](voucher_agent/evolving_gateway.py)作为可选实现。以上是特定环境的历史观测，仓库只保留[核心回归测试](tests)，不含整套压测环境、原始日志或模型权重。

## 本地部署

使用 Python 3 和运行中的 Docker，在仓库根目录执行以下命令。

```bash
python init_env.py
docker compose up --build -d
docker compose ps
```

- [券单助手](http://127.0.0.1:8081/assistant) 可查看试算页面。[接口文档](http://127.0.0.1:8081/docs) 可查看请求结构。无须登录即可请求 `GET /shop-type/list`。
- [Compose](compose.yaml) 使用独立的 MySQL 8.4 和 Redis 7 数据卷。首次启动会建空表，未预置商户、活动或用户。验证码仅保存在开发用 Redis 中，项目未接入真实短信。完整交易需要准备测试账号、门店和券活动。
- 推理为可选组件，需要独立的模型环境。请参阅[网关](voucher_agent/gateway.py)和[业务客户端](app/service/inference.py)。不启用模型也可运行规则试算示例。
- 配置脚本只在缺少 `.env` 时生成随机凭据。停止服务可执行 `docker compose down`，数据卷会保留。

## 项目来源

基于 [baicaiyu1/fastapi-hmdp-redis](https://github.com/baicaiyu1/fastapi-hmdp-redis) 扩展。保留商户缓存、附近检索、签到和社交功能，本分支重点展示优惠决策、并发领券、异步订单处理与推理调度。
