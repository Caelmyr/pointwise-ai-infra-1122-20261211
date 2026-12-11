# KeyStill 馆藏检索工作台

KeyStill 把多馆联合召回的同一候选汇成馆展检索向量。发行端保留接入材料，接收端通过文件加载已发行检索件，可在本地计分和查看已提交的领用记录。代码使用 Python 3.11 标准库。

## 本地运行

```sh
export PYTHONPATH=src
python3 -m keystill --vault ./work demo exhibit
python3 -m keystill --vault ./work handoff sealed-session
python3 -m keystill --vault ./work rehearse reader-drill
python3 -m unittest discover -s tests -v
```

命令输出单行 JSON。发行和领用使用不同目录时，通过 `export` 和 `load-package` 传输。JSON 参数可用 `@路径` 读取文件，或用 `-` 读取标准输入。不带模式参数的 `issue` 自动采用 `sealed` 承诺：终端材料只进入封定联合向量，两家便携馆源的条目和许可随件交付，接收馆离线撤源后按剩余可携授权重新计分；显式 `final`、`portable` 模式保留原流程。`handoff` 用固定冻结输入（两家本地馆权重 1、坐标 2 和 6，终端合作方权重 2、坐标 10）重演封定向量 `7/1` 到撤源后 `6/1` 的完整回执链。

```sh
python3 -m keystill --vault ./work export exhibit > exhibit.json
python3 -m keystill --vault ./desk load-package exhibit @exhibit.json
python3 -m keystill --vault ./desk score exhibit '[1,0]'
python3 -m keystill --vault ./work fanout inspect-august 41 12
```

## JSON 服务

```sh
python3 -m keystill --vault ./desk serve --host 127.0.0.1 --port 8080
curl http://127.0.0.1:8080/healthz
curl -H 'Content-Type: application/json' -d '{"direction":[1,0]}' http://127.0.0.1:8080/score/exhibit
```

容器工作台使用 `docker compose up --build`，宿主端口为 22950。`/vault` 持久目录由 Compose 卷保存。读端无可用候选时，响应的 `status` 为 `empty`，命令参数错误使用 CLI 退出码 2 或 HTTP 400。[接口规范](docs/SPEC.md)记录字段和示例，[工程设计](docs/DESIGN.md)记录文件交接和回执范围。
