// Precache before players connect. ScriptMode_Init clears early event listeners.
if (!("BPStudioAudioRC14" in getroottable()))
    IncludeScript("bpstudio/audio_rc14",getroottable())
