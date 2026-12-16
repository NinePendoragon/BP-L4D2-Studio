// Rebind after every ScriptMode_Init. Multiple installed packs share one scope.
if (!("BPStudioAudioRC17" in getroottable()))
    IncludeScript("bpstudio/audio_rc17",getroottable())
local bpStudio = ::BPStudioAudioRC17
if (!bpStudio.listening()) {
    __CollectGameEventCallbacks(bpStudio)
    printl("[BPStudio] RC17 director listening=" + bpStudio.listening())
}
