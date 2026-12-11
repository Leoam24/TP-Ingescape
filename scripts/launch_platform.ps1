param(
    [ValidateSet("solo", "1v1", "vocal")]
    [string]$Mode = "solo",
    [string]$Device = "",
    [int]$Port = 5670,
    [switch]$MockVoice
)

$Root = Split-Path -Parent $PSScriptRoot
$WhiteboardExe = Join-Path $Root "Whiteboard-win64\Whiteboard-win64\Whiteboard.exe"

$NetArgs = @("--port", "$Port")
if ($Device -ne "") {
    $NetArgs += @("--device", $Device)
}

Write-Host "[LexiSiege] Démarrage de la plateforme ($Mode) sur le port $Port..." -ForegroundColor Cyan

if (Test-Path $WhiteboardExe) {
    Start-Process -FilePath $WhiteboardExe -WorkingDirectory (Split-Path $WhiteboardExe)
    Start-Sleep -Seconds 2
} else {
    Write-Warning "Whiteboard.exe introuvable à $WhiteboardExe — lancez Whiteboard manuellement."
}

$Agents = @(
    @{ Name = "WordBank"; Module = "src.word_bank.agent"; Extra = @() },
    @{ Name = "GameEngine"; Module = "src.game_engine.agent"; Extra = @() },
    @{ Name = "WhiteboardRenderer"; Module = "src.whiteboard_renderer.agent"; Extra = @() }
)

if ($Mode -eq "solo" -or $Mode -eq "1v1") {
    $Agents += @{ Name = "Player1"; Module = "src.typing_client.agent"; Extra = @("--player", "P1") }
}
if ($Mode -eq "1v1") {
    $Agents += @{ Name = "Player2"; Module = "src.typing_client.agent"; Extra = @("--player", "P2") }
}
if ($Mode -eq "vocal") {
    $VoiceExtra = @()
    if ($MockVoice) { $VoiceExtra += "--mock" }
    $Agents += @{ Name = "VoiceRecognizer"; Module = "src.voice_recognizer.agent"; Extra = $VoiceExtra }
}

foreach ($Agent in $Agents) {
    $CmdArgs = @("-m", $Agent.Module, "--name", $Agent.Name) + $NetArgs + $Agent.Extra
    Start-Process -FilePath "python" -ArgumentList $CmdArgs -WorkingDirectory $Root
}

Write-Host "[LexiSiege] Tous les agents ont été lancés. Tapez '!$Mode' dans le chat du Whiteboard !" -ForegroundColor Green
