# 业务输入与读取结果

`new POOL WIDTH OWNERS` 开一个池，向量宽度 1 至 12。`OWNERS` 用馆源标识到 `portable` 或 `terminal` 的映射注册分发权限。支持 24 个馆源、256 次物理片写入和 4096 个逻辑候选。候选格式如下。

```json
{"key":"paper-2","owner":"north","score":-1,"vector":[3,-7]}
```

分数是整数，范围为 −16 至 16。向量坐标是整数，范围为 −100000 至 100000。物理片 `add POOL PIECE JSON_ARRAY` 可带 `null` 占位、短尾片、空片，在片中精确重复同一声明没有附加作用。馆源可以为同一候选分别作证。重复键的分数和向量必须一致，输入冲突拒绝整片。`freeze POOL` 锁定这些声明；已经接收的声明可精确重放。

`preview POOL` 提供冻结池的逻辑键、质量、各坐标的一阶矩与池化向量。权值为 `2**score`，公开的有理数坐标使用既约 `n/d` 字符串，整数也带 `/1`。发行件中 `mass`、`moments` 是固定尺度 `2**16` 的整数，读端的 `mass`、`moments` 使用前述有理数字符串。

## 发行与领取

`issue POOL [MODE]` 将一份发行件保存到发行库。同一冻结池的发行身份由 `seal` 标识。`final` 有汇总件，允许采用终端可用材料。`portable` 保存可随包交付的候选与馆源许可，用于独立领用端。`export POOL` 返回原始发行件。`load-package POOL PACKAGE` 在接收端领取对应发行件。相同发行件的后续领取保留接收端已经提交的回执。`bundle POOL` 显示原发行内容。

`score POOL DIRECTION` 对可读检索向量做点积，方向长度与向量宽度一致。`read POOL` 查看当前读头。`notice POOL NOTICE` 接收携带 `seal`、`owner` 和 `operation` 的撤源通知。`withdraw POOL OWNER OPERATION` 为当前发行件提交相同类型的本地通知。`history POOL` 查看有序回执。`evidence POOL KEY` 查看读端对单个候选当前提供的材料和仍有效的馆源。空读头返回 `status=empty`，查询分数为 `null`。

## HTTP 入口

| 操作 | 路径 | 请求 |
|---|---|---|
| 服务状况 | `GET /healthz` | 无 |
| 冻结池概览 | `GET /pool/{pool}` | 无 |
| 池化预览 | `GET /preview/{pool}` | 无 |
| 接入片 | `POST /add/{pool}` | `piece` 和 `batch` |
| 交付和领取 | `GET /export/{pool}`、`POST /load/{pool}` | 领取传 `package` |
| 读头及历史 | `GET /read/{pool}`、`GET /history/{pool}` | 无 |
| 方向匹配 | `POST /score/{pool}` | `direction` |
| 读取排序 | `POST /rank/{pool}` | `items`，可选 `limit` |
| 本地撤源 | `POST /notice/{pool}` | `notice` |
