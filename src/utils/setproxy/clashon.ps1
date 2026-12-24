# clashon.ps1 - Turn on proxy using Clash
$proxyUrl = "http://127.0.0.1:7890"

# Set in current PowerShell session
$env:HTTP_PROXY = $proxyUrl
$env:HTTPS_PROXY = $proxyUrl
$env:ALL_PROXY = $proxyUrl
$env:http_proxy = $proxyUrl
$env:https_proxy = $proxyUrl
$env:all_proxy = $proxyUrl

# NO_PROXY - Domains that bypass proxy
$noProxyList = @(
    "localhost", "127.0.0.1", "::1",
    ".cn",
    ".baidu.com",
    ".aliyuncs.com", ".aliyun.com", ".alibaba.com", ".taobao.com", ".tmall.com",
    ".163.com", ".netease.com",
    ".qq.com", ".tencent.com", ".weixin.qq.com", ".wechat.com",
    ".sina.com.cn", ".weibo.com",
    ".zhihu.com", ".bilibili.com", ".jd.com", ".pinduoduo.com",
    ".meituan.com", ".dianping.com",
    ".bytedance.com", ".toutiao.com", ".douyin.com", ".volces.com", ".ark.cn-beijing.volcesapi.com",
    ".tsinghua.edu.cn", ".edu.cn", ".ac.cn",
    ".xiaomi.com", ".huawei.com"
)
$noProxyStr = $noProxyList -join ","
$env:NO_PROXY = $noProxyStr
$env:no_proxy = $noProxyStr

# Also set at Process level for robust propagation in the current terminal process block
[Environment]::SetEnvironmentVariable("HTTP_PROXY", $proxyUrl, "Process")
[Environment]::SetEnvironmentVariable("HTTPS_PROXY", $proxyUrl, "Process")
[Environment]::SetEnvironmentVariable("ALL_PROXY", $proxyUrl, "Process")
[Environment]::SetEnvironmentVariable("http_proxy", $proxyUrl, "Process")
[Environment]::SetEnvironmentVariable("https_proxy", $proxyUrl, "Process")
[Environment]::SetEnvironmentVariable("all_proxy", $proxyUrl, "Process")
[Environment]::SetEnvironmentVariable("NO_PROXY", $noProxyStr, "Process")
[Environment]::SetEnvironmentVariable("no_proxy", $noProxyStr, "Process")

if ([string]::IsNullOrEmpty($env:HTTP_PROXY)) {
    Write-Host "Proxy Status: OFF"
} else {
    Write-Host "Proxy Status: ON -> $env:HTTP_PROXY"
}
