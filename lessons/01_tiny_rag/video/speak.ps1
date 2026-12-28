# Turns text into WAV files with a voice that is already part of Windows.
# It is free and works offline. record.mjs calls it for every line without a recording.
#
#   -Lines  a JSON file: [{ "file": "where to save.wav", "text": "what to say" }, ...]
#   -Voice  part of a voice name, for example Mark, Zira, David, Heera or Ravi
param(
    [Parameter(Mandatory)] [string] $Lines,
    [string] $Voice = "Mark"
)
$ErrorActionPreference = "Stop"

# Load the Windows speech engine.
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType = WindowsRuntime]
$synthesizer = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
$found = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices |
    Where-Object { $_.DisplayName -like "*$Voice*" } | Select-Object -First 1
if (-not $found) { throw "This computer has no voice called '$Voice'." }
$synthesizer.Voice = $found
$synthesizer.Options.SpeakingRate = 0.95   # slightly slow, for people who are learning

# Windows creates speech in the background. This finds the .NET method that waits for it.
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq "AsTask" -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1
$asTask = $asTask.MakeGenericMethod([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])

# Say every line and save it.
foreach ($line in (Get-Content -Raw -Encoding UTF8 $Lines | ConvertFrom-Json)) {
    $speech = $asTask.Invoke($null, @($synthesizer.SynthesizeTextToStreamAsync($line.text))).Result
    $source = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($speech)
    $target = [System.IO.File]::Create($line.file)
    $source.CopyTo($target)
    $target.Close()
}
