$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$secret = Read-Host "Telegram bot token" -AsSecureString
try {
    $env:BOT_TOKEN = [System.Net.NetworkCredential]::new('', $secret).Password
    $env:ADMIN_ID = Read-Host "Seller numeric Telegram ID"
    $env:SHOP_DB = Join-Path $PSScriptRoot 'orders.db'
    python bot.py
} finally {
    Remove-Item Env:BOT_TOKEN, Env:ADMIN_ID, Env:SHOP_DB -ErrorAction SilentlyContinue
}
