# GitHub 加速访问备忘（本机实测可用）

适用：从本机（或用户网络）拉 GitHub Release 资产、raw 文件、仓库压缩包时，`github.com` / `objects.githubusercontent.com` 经常超时。

## 1. 加速前缀

在**完整 GitHub 链接**前面拼一个前缀即可：

```
https://v4.gh-proxy.org/<原始 GitHub 链接>
```

示例（公开仓库）：

```bash
# Release 资产
curl -L -o tool.exe \
  "https://v4.gh-proxy.org/https://github.com/OWNER/REPO/releases/download/v1.2.3/tool.exe"

# 仓库源码包
curl -L -o repo.zip \
  "https://v4.gh-proxy.org/https://github.com/OWNER/REPO/archive/refs/heads/main.zip"

# raw 文件
curl -L "https://v4.gh-proxy.org/https://raw.githubusercontent.com/OWNER/REPO/main/README.md"
```

其他可用镜像（前缀形式相同，成功率随网络变化，按顺序尝试）：

```
https://v4.gh-proxy.org/
https://ghproxy.net/
https://ghfast.top/
https://gh.llkk.cc/
```

## 2. 私有仓库：必须带 Token（否则 404）

代理只能拿到「匿名可访问」的内容。私有仓库的 release 资产要走 **API 资产地址**并带上 token：

```bash
TOKEN=$(gh auth token)
ASSET_ID=$(gh api repos/OWNER/REPO/releases/tags/v1.2.3 \
             --jq '.assets[] | select(.name=="tool.exe") | .id')

curl -L --retry 2 -o tool.exe \
  -H "Authorization: token $TOKEN" \
  -H "Accept: application/octet-stream" \
  "https://v4.gh-proxy.org/https://api.github.com/repos/OWNER/REPO/releases/assets/$ASSET_ID"
```

要点：

* 用 **`api.github.com/.../releases/assets/<id>`**，不要用 `github.com/.../releases/download/...`（后者对私有仓库会 404）；
* 必须同时带 `Accept: application/octet-stream`，否则拿到的是 JSON 元数据；
* `gh api` 返回里的 `digest` 字段就是官方 sha256，下载后应比对：
  ```bash
  sha256sum tool.exe   # 与 gh release view 里的 digest 对比
  ```

## 3. 校验与常见坑

| 现象 | 原因 / 处理 |
| --- | --- |
| 下载到 9 字节内容（`Not Found`） | 私有仓库没带 token，或镜像不支持该路径 → 换 API 资产地址 + token |
| `curl: (23) Failure writing output to destination` | 目标目录不可写（`/tmp/xxx` 可能属别人）→ 换到自己的工作目录 |
| 下载被截断（大小小于 API 里的 `size`） | 连接超时 → `curl -L --retry 3 -C -` 断点续传，或换镜像 |
| `gh release download` 报 `fatal: not a git repository` | 该命令要在仓库目录内执行，或改用上面的 curl 方案 |

## 4. 本项目里的现成脚本

`tools/ghfetch.sh`（工作区内）：

```bash
tools/ghfetch.sh OWNER/REPO v1.2.3 tool.exe ./tool.exe   # 自动加 token + 校验大小
```

脚本会：解析资产 id → 走 `v4.gh-proxy.org` 下载 → 打印 `size` 与 `sha256`，便于和 release digest 对照。
