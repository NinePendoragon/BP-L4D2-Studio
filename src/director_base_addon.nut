// Rebind after every ScriptMode_Init. Multiple installed packs share one scope.
if (!("BPStudioAudioRC14" in getroottable()))
    IncludeScript("bpstudio/audio_rc14",getroottable())
local bpStudio = ::BPStudioAudioRC14
if (!bpStudio.listening()) {
    __CollectGameEventCallbacks(bpStudio)
    printl("[BPStudio] RC14 director listening=" + bpStudio.listening())
}
