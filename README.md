# hello-llm

本 README 记录实验所用服务器的机器配置。数据于 2026-11-29 在容器内通过 `lscpu`、`npu-smi`、`pip list` 等命令采集。

## 硬件

| 项目 | 配置 |
| --- | --- |
| CPU | 鲲鹏 920（aarch64），物理机 192 核，8 个 NUMA 节点 × 24 核，单核单线程，最高 2.6 GHz |
| 内存 | 物理机 1.0 TiB，无 swap |
| NPU | 1 × 昇腾 910B3（板卡 IT21HMDC_Bin6），64 GB HBM，20 个 AI Core，PCIe `0000:C2:00.0` |
| NPU 亲和 | NUMA 节点 6（CPU 144–167） |
| 本地磁盘 | `/`（overlay）1.8 TB，可用约 1.1 TB；`/home/work` 1.8 TB，可用约 1.7 TB |
| 共享存储 | `/opt/dpcvol/models`，1.8 PB |

## 容器配额

运行环境是 Kubernetes 单卡 Pod（Burstable）。`nproc`、`free` 显示的是物理机数值，实际可用资源受 cgroup 配额限制：

| 资源 | 配额 |
| --- | --- |
| CPU | 22 核（`cpu.cfs_quota_us` 2200000 / `cpu.cfs_period_us` 100000） |
| 内存 | 110 GiB（`memory.limit_in_bytes` 118111600640） |

## 系统与软件栈

| 项目 | 版本 |
| --- | --- |
| 操作系统 | EulerOS 2.0 (SP12)，aarch64 |
| 内核 | 5.10.0-182.0.0.95.h3452.eulerosv2r13.aarch64 |
| 昇腾驱动 / 固件 | 25.5.1 |
| CANN Toolkit | 8.5.0（`/usr/local/Ascend/cann-8.5.0`） |
| glibc / GCC | 2.34 / 10.3.1 |
| Git | 2.33.0 |

### Python 环境

容器内有两套 Python，默认的 `python3` 是第一套：

| 包 | 默认 `python3`（`/usr1/python/.../python-25.50.20`） | `/usr/bin/python3` |
| --- | --- | --- |
| Python | 3.11.4 | 3.11.5 |
| torch | 2.3.1 | 2.3.1 |
| torch_npu | 未安装 | 2.9.0 |
| torchvision | 0.18.1 | 0.18.1 |
| torchaudio | 未安装 | 2.9.1 |
| transformers | 未安装 | 4.57.6 |
| vllm | 未安装 | 0.14.1 |
| mindspore | 2.4.0 | 2.4.0 |
| numpy | 1.25.2 | 1.25.2 |

## 网络

容器可以访问国内网络（如 PyPI 清华镜像），但无法直连 GitHub（`github.com` 的 443 和 22 端口都不通），推送代码需要配置代理。
