@echo off
:: clashon.bat - Turn on proxy using Clash (current session only)
set "PROXY=http://127.0.0.1:7890"
set HTTP_PROXY=%PROXY%
set HTTPS_PROXY=%PROXY%
set ALL_PROXY=%PROXY%
set http_proxy=%PROXY%
set https_proxy=%PROXY%
set all_proxy=%PROXY%

:: NO_PROXY - Domains that bypass proxy
set "NO_PROXY=localhost,127.0.0.1,::1,.cn,.baidu.com,.aliyuncs.com,.aliyun.com,.alibaba.com,.taobao.com,.tmall.com,.163.com,.netease.com,.qq.com,.tencent.com,.weixin.qq.com,.wechat.com,.sina.com.cn,.weibo.com,.zhihu.com,.bilibili.com,.jd.com,.pinduoduo.com,.meituan.com,.dianping.com,.bytedance.com,.toutiao.com,.douyin.com,.volces.com,.ark.cn-beijing.volcesapi.com,.tsinghua.edu.cn,.edu.cn,.ac.cn,.xiaomi.com,.huawei.com"
set no_proxy=%NO_PROXY%

echo Proxy Status: ON -^> %PROXY%
echo (Note: In batch mode, this affects current process only)
