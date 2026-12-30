<#
.SYNOPSIS
Shows the OpenCode server URL in a Windows notification.
#>
param(
    [string]$Url = "http://127.0.0.1:4096",
    [switch]$NoToast
)

$ErrorActionPreference = "Stop"
Write-Output "OpenCode server: $Url"

if ($NoToast) { exit 0 }

try {
    [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
    [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
    $template = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent(
        [Windows.UI.Notifications.ToastTemplateType]::ToastText02
    )
    $texts = $template.GetElementsByTagName("text")
    $texts.Item(0).AppendChild($template.CreateTextNode("OpenCode Server")) | Out-Null
    $texts.Item(1).AppendChild($template.CreateTextNode($Url)) | Out-Null
    $toast = [Windows.UI.Notifications.ToastNotification]::new($template)
    [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("OpenCode").Show($toast)
} catch {
    Write-Warning "OpenCode notification failed: $($_.Exception.Message)"
}
