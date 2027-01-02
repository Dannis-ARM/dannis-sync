# clashon.ps1 - Turn on proxy using Clash (current process only)
$proxyUrl = "http://127.0.0.1:7890"
$noProxy = @(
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
) -join ","

foreach ($name in "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy") {
    Set-Item "Env:$name" $proxyUrl
}
foreach ($name in "NO_PROXY", "no_proxy") {
    Set-Item "Env:$name" $noProxy
}

Write-Host "Proxy Status: ON -> $proxyUrl"
