# 业务输入与读取结果

`new POOL WIDTH OWNERS` 开一个池，向量宽度 1 至 12。`OWNERS` 用馆源标识到 `portable` 或 `terminal` 的映射注册分发权限。支持 24 个馆源、256 次物理片写入和 4096 个逻辑候选。候选格式如下。

```json
{"key":"paper-2","owner":"north","score":-1,"vector":[3,-7]}
```

分数是整数，范围为 −16 至 16。向量坐标是整数，范围为 −100000 至 100000。物理片 `add POOL PIECE JSON_ARRAY` 可带 `null` 占位、短尾片、空片，在片中精确重复同一声明没有附加作用。馆源可以为同一候选分别作证。重复键的分数和向量必须一致，输入冲突拒绝整片。`freeze POOL` 锁定这些声明；已经接收的声明可精确重放。

`preview POOL` 提供冻结池的逻辑键、质量、各坐标的一阶矩与池化向量。权值为 `2**score`，公开的有理数坐标使用既约 `n/d` 字符串，整数也带 `/1`。池化向量是本池全部有效候选按权值的唯一加权平均：一阶矩除以总质量，与物理切片、到达顺序、短尾、`null` 填充和精确重送无关；重新分片只改变物理片回执，不改变发行向量与查询分数。发行件中 `mass`、`moments` 是固定尺度 `2**16` 的整数，读端的 `mass`、`moments` 使用前述有理数字符串。

## 发行与领取

`issue POOL [MODE]` 将一份发行件保存到发行库。同一冻结池的发行身份由 `seal` 标识；同一场次只允许一件发行，已发行后不能换发另一种承诺。不带模式参数的 `issue` 落实自动的 `sealed` 承诺：

- 封定联合检索向量按全部有效材料（含 `terminal` 馆源）的权值计算，终端授权的候选只进入该联合向量，从不以可独立重算的原始条目离开发行端。
- 两家 `portable` 馆源的候选条目与逐项馆源许可随件交付，另带 `portable_fingerprint` 把可携子集绑定到封定聚合。接收馆无需发行端原始池即可凭随件许可撤回任一馆源，撤源后的读头只按仍有有效可携授权的候选重新加权；终端材料无法被单独撤回或重算，因此首次撤源后联合向量即切换为可携子集的加权平均。
- 撤源前读头与查询分数等于封定联合向量；全部可携授权撤回后读头为 `status=empty`、查询分数为 `null`，封定归档向量保持不变。

显式模式仍可处理原有流程：`final` 只有汇总件，允许采用终端可用材料，读端不可修订；`portable` 只保存可随包交付的候选与馆源许可，用于独立领用端，聚合不含终端材料。`export POOL` 返回原始发行件。`load-package POOL PACKAGE` 在接收端领取对应发行件，领取时重新校验封印、字段集、可携子集指纹与聚合一致性。相同发行件的后续领取保留接收端已经提交的回执。`bundle POOL` 显示原发行内容。

`score POOL DIRECTION` 对可读检索向量做点积，方向长度与向量宽度一致。`read POOL` 查看当前读头。`notice POOL NOTICE` 接收携带 `seal`、`owner` 和 `operation` 的撤源通知；只要候选还剩任一未撤回的可携馆源授权，它就继续计入当前查询，只有全部授权失效时才撤出。`withdraw POOL OWNER OPERATION` 为当前发行件提交相同类型的本地通知；同一 `operation` 精确重放返回原回执，读头不会回到旧状态。`history POOL` 查看有序回执。`evidence POOL KEY` 查看读端对单个候选当前提供的材料和仍有效的馆源。空读头返回 `status=empty`，查询分数为 `null`。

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
