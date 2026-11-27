param(
  [Parameter(Mandatory=$true)][string]$Text,
  [Parameter(Mandatory=$true)][string]$Output
)
# Synthetic Czech speech only; no microphone or Windows playback is used.
Add-Type -AssemblyName System.Speech
$fixtureSpeaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
  $fixtureSpeaker.SelectVoice('Microsoft Jakub')
  $fixtureFormat = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(
    16000,
    [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
    [System.Speech.AudioFormat.AudioChannel]::Mono
  )
  $fixtureSpeaker.SetOutputToWaveFile($Output, $fixtureFormat)
  $fixtureSpeaker.Speak($Text)
} finally {
  $fixtureSpeaker.Dispose()
}
